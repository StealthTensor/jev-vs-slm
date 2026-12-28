"""Takes the small model's costliest move of a saved game and asks again, with the "facts" line added.

Usage: uv run python -m scripts.lesson GAME_ID
Writes results/lessons/GAME_ID.json, which the clip shows. Each question is asked three times.
"""
from __future__ import annotations

import argparse
from typing import Any

import chess

from arena.live import LESSONS, load_game
from arena.players import Player
from arena.position import check_moves, describe_move
from arena.slm import SPECS, LlamaServer, SlmPlayer
from arena.store import write_json

TIMES = 3


def worst_move(game: dict[str, Any]) -> int:
    """Index of the small model's costliest blunder."""
    blunders = [index for index, ply in enumerate(game["plies"]) if ply["by"] == "slm" and ply["blunder"]]
    if not blunders:
        raise ValueError("the small model made no blunder in this game")
    return max(blunders, key=lambda index: game["plies"][index]["loss"])


def teach(game: dict[str, Any], plain: Player, warned: Player) -> dict[str, Any]:
    index = worst_move(game)
    played = game["plies"][index]["san"]
    board = check_moves([*game["opening"], *(ply["uci"] for ply in game["plies"][:index])])
    before = [plain.decide(board).san for _ in range(TIMES)]
    after = [warned.decide(board).san for _ in range(TIMES)]
    move, instead = board.parse_san(played), board.parse_san(after[0])
    told = describe_move(board, move, "described")
    return {
        "fen": board.fen(), "played": played, "uci": move.uci(), "told": told,
        "added": describe_move(board, move, "facts").removeprefix(told).removeprefix("; "),
        "instead": after[0], "insteadUci": instead.uci(),
        "insteadPiece": chess.piece_name(board.piece_type_at(instead.from_square)),
        "piece": chess.piece_name(board.piece_type_at(move.from_square)),
        "askedPlain": before, "askedWarned": after,
        "isSteady": set(before) == {played} and len(set(after)) == 1 and after[0] != played,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("game")
    game_id = parser.parse_args().game
    game = load_game(game_id)
    if game is None:
        parser.error(f"no saved game called {game_id}")
    with LlamaServer(SPECS[game["opponent"]]) as server:
        lesson = teach(game, SlmPlayer(server, "described"), SlmPlayer(server, "facts"))
    write_json(LESSONS / f"{game_id}.json", lesson, indent=1)
    print(f"told {lesson['told']!r}: played {lesson['askedPlain']}; told also {lesson['added']!r}: played {lesson['askedWarned']}")


if __name__ == "__main__":
    main()
