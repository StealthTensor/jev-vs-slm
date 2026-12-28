"""Builds the fixed test set: positions from lopsided Stockfish games, every legal move judged.

Usage: uv run python -m scripts.make_positions --count 200
"""
from __future__ import annotations

import argparse
import json
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import chess

from arena.referee import Referee

OUT = Path(__file__).parent.parent / "results/positions.json"
WORKERS = 3
MIN_PLY, MAX_PLY = 6, 70
SLOPPY = 0.35  # share of moves picked at random, so positions look like beginner games
MIN_LEGAL = 5
PER_GAME = 4
OPEN_GAME = (15.0, 85.0)  # keep positions where the choice still matters


def _one_game(seed: int) -> list[dict]:
    """Play a sloppy game and keep a few undecided positions from it, moves included."""
    rng = random.Random(seed)
    board, kept = chess.Board(), []
    wanted = set(rng.sample(range(MIN_PLY, MAX_PLY), 10))
    with Referee(depth=9) as judge:
        while not board.is_game_over() and board.ply() < MAX_PLY and len(kept) < PER_GAME:
            if board.ply() in wanted and board.legal_moves.count() >= MIN_LEGAL:
                judged = judge.judge(board)
                if OPEN_GAME[0] <= judged.best <= OPEN_GAME[1]:
                    kept.append({"seed": seed, "moves": [move.uci() for move in board.move_stack], "worth": judged.worth})
            sloppy = rng.random() < SLOPPY
            board.push(rng.choice(list(board.legal_moves)) if sloppy else judge.quick_move(board))
    return kept


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=200)
    count = parser.parse_args().count
    positions: list[dict] = json.loads(OUT.read_text()) if OUT.exists() else []
    done = max((item["seed"] for item in positions), default=-1) + 1
    OUT.parent.mkdir(exist_ok=True)
    with ThreadPoolExecutor(WORKERS) as pool:
        for first in range(done, done + 400, WORKERS * 2):
            seeds = range(first, first + WORKERS * 2)
            positions = positions + [item for game in pool.map(_one_game, seeds) for item in game]
            OUT.write_text(json.dumps(positions))  # saved as it goes, so it can be resumed
            print(f"{len(positions)}/{count}", flush=True)
            if len(positions) >= count:
                break
    OUT.write_text(json.dumps(positions[:count]))
    print(f"wrote {min(len(positions), count)} positions to {OUT}")


if __name__ == "__main__":
    main()
