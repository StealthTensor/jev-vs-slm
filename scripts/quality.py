"""Scores a player on the fixed test set: how much winning chance does each move throw away?

Usage:
  uv run python -m scripts.quality jev --style described
  uv run python -m scripts.quality qwen --style described [--think 200]
  uv run python -m scripts.quality --table
Answers are saved one by one in results/answers/, so a run can be stopped and resumed.
An answer only counts while its position and prompt are exactly what the code would ask today.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import statistics as stats
from contextlib import closing, nullcontext
from functools import cache
from pathlib import Path
from typing import Any

from arena import jev_client
from arena.jev_cache import saved_ask
from arena.players import CarefulPlayer, GreedyPlayer, JevPlayer, Player
from arena.position import STYLES, check_moves, describe_moves, describe_state, instructions
from arena.referee import BLUNDER
from arena.running import exit_cleanly_on_kill, in_parallel
from arena.slm import SPECS, LlamaServer, SlmPlayer
from arena.store import append_row, read_rows, write_json

RESULTS = Path(__file__).parent.parent / "results"
ANSWERS = RESULTS / "answers"
JEV_WORKERS = 4
BOOTSTRAPS = 2000
BEST = 0.5  # a move this close to the engine's favourite counts as a best move


@cache
def load_positions() -> list[dict[str, Any]]:
    return json.loads((RESULTS / "positions.json").read_text())


@cache
def question_id(index: int, style: str) -> str:
    """Changes whenever the position or a single word of the prompt changes."""
    board = check_moves(load_positions()[index]["moves"])
    asked = [describe_state(board, style), instructions(board), describe_moves(board, style)]
    return hashlib.sha256(json.dumps(asked).encode()).hexdigest()[:16]


def valid_rows(path: Path) -> dict[int, dict[str, Any]]:
    """Saved answers by position, without any that belong to an older prompt or test set."""
    style = path.stem.split("-")[1]
    return {
        row["position"]: row for row in read_rows(path)
        if row["position"] < len(load_positions()) and row.get("question") == question_id(row["position"], style)
    }


def answer_all(player: Player, name: str, style: str, count: int, workers: int) -> None:
    path = ANSWERS / f"{name}.jsonl"
    done = valid_rows(path)
    todo = [index for index in range(count) if index not in done]

    def answer(index: int) -> dict[str, Any]:
        made = player.decide(check_moves(load_positions()[index]["moves"]))
        return {
            "position": index, "question": question_id(index, style), "san": made.san, "ms": round(made.latency_ms),
            "p": max((made.probabilities or {}).values(), default=None), "illegal": made.illegal,
            "rambled": made.rambled, "read": made.tokens_read, "wrote": made.tokens_written,
        }

    with closing(in_parallel(answer, todo, workers)) as answers:
        for finished, row in enumerate(answers, len(done) + 1):
            append_row(path, row)
            if finished % 25 == 0:
                print(f"{name}: {finished}/{count}", flush=True)


def interval(values: list[float]) -> tuple[float, float]:
    """95% range for the mean, by resampling."""
    rng = random.Random(0)
    means = sorted(stats.fmean(rng.choices(values, k=len(values))) for _ in range(BOOTSTRAPS))
    return means[int(0.025 * BOOTSTRAPS)], means[int(0.975 * BOOTSTRAPS)]


def score(name: str, choices: dict[int, list[str]], rows: list[dict[str, Any]]) -> dict[str, Any]:
    """`choices` holds the move picked in each position, or all moves the player picks between at random."""
    positions = load_positions()

    def losses(index: int) -> list[float]:
        worth = positions[index]["worth"]
        return [max(worth.values()) - worth[san] for san in choices[index]]

    lost = [losses(index) for index in choices]
    mean_loss = [stats.fmean(group) for group in lost]
    low, high = interval(mean_loss)

    def share(test) -> float:
        return round(100 * stats.fmean(stats.fmean(test(loss) for loss in group) for group in lost), 1)

    def average(field: str, scale: float = 1) -> float | None:
        return round(scale * stats.fmean(row[field] if scale == 1 else bool(row[field]) for row in rows), 1) if rows else None

    return {
        "player": name, "positions": len(choices), "complete": len(choices) == len(positions),
        "loss": round(stats.fmean(mean_loss), 2), "low": round(low, 2), "high": round(high, 2),
        "best_move": share(lambda loss: loss < BEST), "blunders": share(lambda loss: loss >= BLUNDER),
        "illegal": average("illegal", 100), "rambled": average("rambled", 100),
        "median_ms": round(stats.median(row["ms"] for row in rows)) if rows else None,
        "tokens_read": average("read"), "tokens_written": average("wrote"),
    }


def yardsticks() -> list[dict[str, Any]]:
    """Scripted players, averaged over every move they pick between, so no lucky seed decides."""
    boards = {index: check_moves(item["moves"]) for index, item in enumerate(load_positions())}
    return [
        score("random", {index: list(load_positions()[index]["worth"]) for index in boards}, []),
        score("greedy", {index: GreedyPlayer().equally_good(board) for index, board in boards.items()}, []),
        score("careful", {index: CarefulPlayer().equally_good(board) for index, board in boards.items()}, []),
    ]


def table() -> list[dict[str, Any]]:
    models = []
    for path in sorted(ANSWERS.glob("*.jsonl")):
        rows = valid_rows(path)
        if rows:
            models.append(score(path.stem, {index: [row["san"]] for index, row in rows.items()}, list(rows.values())))
    return sorted([*yardsticks(), *models], key=lambda item: item["loss"])


def print_table(rows: list[dict[str, Any]]) -> None:
    fields = ("best_move", "blunders", "illegal", "rambled", "median_ms", "tokens_read", "tokens_written")
    print(f"{'player':24}{'n':>5}{'loss':>7}{'95% range':>13}" + "".join(f"{name.split('_')[-1]:>10}" for name in fields))
    for row in rows:
        spread = f"{row['low']:.1f}-{row['high']:.1f}"
        values = "".join(f"{'-' if row[name] is None else row[name]:>10}" for name in fields)
        note = "" if row["complete"] else "  unfinished"
        print(f"{row['player']:24}{row['positions']:>5}{row['loss']:>7.1f}{spread:>13}{values}{note}")


def player_name(player: str, style: str, think: int) -> str:
    """Names the answers file. Another Jev version gets its own, so versions are never mixed."""
    name = jev_client.slug(jev_client.model()) if player == "jev" else player
    return f"{name}-{style}" + (f"-think{think}" if think else "")


def make_player(args: argparse.Namespace, server: LlamaServer | None) -> Player:
    return SlmPlayer(server, args.style, args.think) if server else JevPlayer(args.style, saved_ask)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("player", nargs="?", choices=["jev", *SPECS])
    parser.add_argument("--style", choices=STYLES, default="described")
    parser.add_argument("--think", type=int, default=0, help="tokens the small model may think for")
    parser.add_argument("--limit", type=int, default=None, help="only the first N positions")
    parser.add_argument("--table", action="store_true", help="only print the scores so far")
    args = parser.parse_args()
    exit_cleanly_on_kill()
    if args.player:
        name = player_name(args.player, args.style, args.think)
        count = min(args.limit or len(load_positions()), len(load_positions()))
        is_slm = args.player in SPECS
        with LlamaServer(SPECS[args.player]) if is_slm else nullcontext() as server:
            answer_all(make_player(args, server), name, args.style, count, 1 if is_slm else JEV_WORKERS)
    rows = table()
    write_json(RESULTS / "quality.json", rows, indent=1)
    print_table(rows)


if __name__ == "__main__":
    main()
