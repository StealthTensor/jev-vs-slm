"""Plays Jev against one opponent: every opening twice, once with each colour.

Usage:
  uv run python -m scripts.tournament qwen --style described
  uv run python -m scripts.tournament --table
Each game is saved in results/games/ as soon as it ends, so a run can be stopped and resumed.
Exits with code 75 when Jev's quota is used up: run it again after the reset.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from contextlib import nullcontext
from typing import Any

import chess

from arena import jev_client
from arena.jev_client import JevLimit
from arena.live import GAMES, ply_view
from arena.match import GameRecord, adjudicate, final_board, play_game, to_pgn
from arena.players import CarefulPlayer, GreedyPlayer, JevPlayer, Player, RandomPlayer
from arena.jev_cache import saved_ask_or_stop
from arena.position import STYLES, check_moves
from arena.referee import BLUNDER, Referee, win_percent
from arena.running import exit_cleanly_on_kill, in_parallel
from arena.slm import SPECS, LlamaServer, SlmPlayer
from arena.store import write_json

SCRIPTED = {"random": RandomPlayer, "greedy": GreedyPlayer, "careful": CarefulPlayer}
TALK_EVERY = 3
TRY_LATER = 75  # exit code: the quota is used up, run the same command again after the reset
WORKERS = 2
SCRIPTED_WORKERS = 4
OPENINGS = {
    "italian": "e2e4 e7e5 g1f3 b8c6 f1c4 f8c5",
    "queens-gambit": "d2d4 d7d5 c2c4 e7e6 b1c3 g8f6",
    "sicilian": "e2e4 c7c5 g1f3 d7d6 d2d4 c5d4",
    "french": "e2e4 e7e6 d2d4 d7d5 b1c3 g8f6",
    "caro-kann": "e2e4 c7c6 d2d4 d7d5 b1c3 d5e4",
    "london": "d2d4 d7d5 c1f4 g8f6 e2e3 c7c5",
    "english": "c2c4 e7e5 b1c3 g8f6 g1f3 b8c6",
    "scandinavian": "e2e4 d7d5 e4d5 d8d5 b1c3 d5a5",
}


def annotate(record: GameRecord, jev_white: bool, talker: SlmPlayer | None) -> list[dict[str, Any]]:
    """Add what the page shows: each position, the referee's view, and the small model's banter."""
    board, plies = check_moves(record.opening), []
    with Referee(depth=10) as referee:
        for ply in record.plies:
            by_jev = (ply.color == "white") == jev_white
            judged = referee.judge(board)
            loss = judged.loss(ply.decision.san)
            view = ply_view(board, ply.decision)
            board.push(chess.Move.from_uci(ply.uci))
            white_share = win_percent(referee.white_centipawns(board)) / 100 if not board.is_game_over() else (
                {"1-0": 1.0, "0-1": 0.0}.get(board.result(), 0.5)
            )
            slm_turn = len([p for p in plies if p["by"] == "slm"])
            speaks = talker and not by_jev and (loss >= BLUNDER or slm_turn % TALK_EVERY == 0)
            plies.append({
                **view, "by": "jev" if by_jev else "slm", "fen": board.fen(),
                "loss": round(loss, 1), "blunder": loss >= BLUNDER,
                "jevShare": round(white_share if jev_white else 1 - white_share, 3),
                "talk": talker.trash_talk(board, ply.decision.san) if speaks else "",
            })
    return plies


def save_game(key: str, opening: str, jev_white: bool, style: str, opponent: Player, talk: bool) -> dict[str, Any]:
    game_id = f"{key}-{style}-{opening}-{'w' if jev_white else 'b'}"
    path = GAMES / f"{game_id}.json"
    if path.exists():
        return json.loads(path.read_text())
    jev = JevPlayer(style, saved_ask_or_stop)
    white, black = (jev, opponent) if jev_white else (opponent, jev)
    record = play_game(white, black, tuple(OPENINGS[opening].split()))
    if record.result == "*":
        with Referee() as referee:
            record = adjudicate(record, referee.white_centipawns(final_board(record)))
    talker = opponent if talk and isinstance(opponent, SlmPlayer) else None
    game = {
        "id": game_id, "title": f"{opponent.name}, {opening.replace('-', ' ')}, Jev {'White' if jev_white else 'Black'}",
        "opponent": key, "opponentName": opponent.name, "white": "jev" if jev_white else key,
        "black": key if jev_white else "jev", "style": style, "jevModel": jev_client.model(), "result": record.result, "reason": record.reason,
        "opening": list(record.opening), "start": check_moves(record.opening).fen(),
        "jevScore": record.score_for(jev.name), "plies": annotate(record, jev_white, talker), "pgn": to_pgn(record),
    }
    write_json(path, game)
    print(f"{game_id}: {game['result']} {game['reason']}, {len(game['plies'])} moves", flush=True)
    return game


def standings() -> list[dict[str, Any]]:
    games = [json.loads(path.read_text()) for path in sorted(GAMES.glob("*.json"))]
    rows = []
    for key, style in sorted({(game["opponent"], game["style"]) for game in games}):
        group = [game for game in games if (game["opponent"], game["style"]) == (key, style)]
        scores = Counter(game["jevScore"] for game in group)

        def rate(side: str) -> float:
            moves = [ply for game in group for ply in game["plies"] if ply["by"] == side]
            return round(100 * sum(ply["blunder"] for ply in moves) / max(len(moves), 1), 1)

        rows.append({
            "opponent": group[0]["opponentName"], "style": style, "games": len(group),
            "jev_wins": scores[1.0], "draws": scores[0.5], "jev_losses": scores[0.0],
            "jev_blunders": rate("jev"), "opponent_blunders": rate("slm"),
            "judged": sum("judged" in game["reason"] for game in group),
        })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("opponent", nargs="?", choices=[*SCRIPTED, *SPECS])
    parser.add_argument("--style", choices=STYLES, default="described")
    parser.add_argument("--openings", type=int, default=len(OPENINGS))
    parser.add_argument("--table", action="store_true", help="only print the results so far")
    parser.add_argument("--silent", action="store_true", help="no trash talk")
    args = parser.parse_args()
    exit_cleanly_on_kill()
    if args.opponent:
        jobs = [(opening, jev_white) for opening in list(OPENINGS)[: args.openings] for jev_white in (True, False)]
        is_slm = args.opponent in SPECS
        with LlamaServer(SPECS[args.opponent], slots=WORKERS) if is_slm else nullcontext() as server:
            def run(job: tuple[str, bool]) -> None:
                seed = jobs.index(job)
                player = SlmPlayer(server, args.style) if server else SCRIPTED[args.opponent](seed)
                save_game(args.opponent, job[0], job[1], args.style, player, not args.silent)
            try:
                list(in_parallel(run, jobs, WORKERS if is_slm else SCRIPTED_WORKERS))
            except JevLimit as limit:
                print(limit, flush=True)
                sys.exit(TRY_LATER)
    rows = standings()
    write_json(GAMES.parent / "standings.json", rows, indent=1)
    for row in rows:
        print(f"{row['opponent']:14}{row['style']:11} {row['games']:>3} games  Jev +{row['jev_wins']} ={row['draws']} "
              f"-{row['jev_losses']}  blunders Jev {row['jev_blunders']}% / them {row['opponent_blunders']}%  "
              f"({row['judged']} judged at the move limit)")


if __name__ == "__main__":
    main()
