"""What the web page needs: whose move it is, one move at a time, and saved games."""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any

import chess

from arena.jev_client import DEFAULT_MODEL, slug
from arena.match import verdict
from arena.players import Decision, GreedyPlayer, JevPlayer, Player, RandomPlayer
from arena.position import check_moves
from arena.slm import SPECS, LlamaServer, SlmPlayer

GAMES = Path(__file__).parent.parent / "results/games"
LESSONS = GAMES.parent / "lessons"
TOP_MOVES = 8
GAME_ID = re.compile(r"[a-z0-9-]{1,80}")


def describe_position(moves: list[str]) -> dict[str, Any]:
    board = check_moves(moves)
    over = verdict(board)
    return {
        "fen": board.fen(),
        "turn": "white" if board.turn == chess.WHITE else "black",
        "check": chess.square_name(board.king(board.turn)) if board.is_check() else None,
        "legal": {} if over else {move.uci(): board.san(move) for move in board.legal_moves},
        "result": over[0] if over else None,
        "reason": over[1] if over else None,
    }


def ply_view(board: chess.Board, decision: Decision) -> dict[str, Any]:
    """A decision as the page draws it. `board` is the position before the move."""
    ranked = list((decision.probabilities or {}).items())[:TOP_MOVES]
    return {
        "uci": board.parse_san(decision.san).uci(),
        "san": decision.san,
        "ms": round(decision.latency_ms),
        "illegal": decision.illegal,
        "rambled": decision.rambled,
        "thought": decision.thought,
        "options": [{"san": san, "uci": board.parse_san(san).uci(), "p": round(p, 4)} for san, p in ranked],
    }


class LivePlayers:
    """Hands out players by key. At most one small model is kept on the graphics card."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._server: LlamaServer | None = None

    @staticmethod
    def roster() -> list[dict[str, Any]]:
        jev = {"key": "jev", "name": "Jev", "maker": "TypeSafe", "params": "", "ready": True}
        slms = [
            {"key": s.key, "name": s.name, "maker": s.maker, "params": s.params, "ready": s.path.exists()}
            for s in SPECS.values()
        ]
        return [jev, *slms]

    def _slm(self, key: str, style: str) -> SlmPlayer:
        if self._server is None or self._server.spec.key != key or not self._server.running:
            self.close()
            self._server = LlamaServer(SPECS[key]).__enter__()
        return SlmPlayer(self._server, style)

    def _player(self, key: str, style: str) -> Player:
        scripted = {"random": RandomPlayer, "greedy": GreedyPlayer}
        return scripted[key]() if key in scripted else JevPlayer(style)

    def move(self, key: str, moves: list[str], style: str) -> dict[str, Any]:
        board = check_moves(moves)
        if key in SPECS:
            with self._lock:
                return ply_view(board, self._slm(key, style).decide(board))
        return ply_view(board, self._player(key, style).decide(board))

    def talk(self, key: str, moves: list[str], opponent: str) -> str:
        board = check_moves(moves)
        before = check_moves(moves[:-1])
        with self._lock:
            return self._slm(key, "described").trash_talk(board, before.san(board.peek()), opponent)

    def close(self) -> None:
        if self._server:
            self._server.stop()
            self._server = None


def list_games() -> list[dict[str, Any]]:
    keep = ("id", "title", "opponent", "opponentName", "white", "jevScore", "result", "reason", "style")
    games = [json.loads(path.read_text()) for path in sorted(GAMES.glob("*.json"))]
    return [{**{key: game.get(key) for key in keep}, "length": len(game["plies"])} for game in games]


def load_game(game_id: str) -> dict[str, Any] | None:
    if not GAME_ID.fullmatch(game_id):
        return None
    path, lesson = GAMES / f"{game_id}.json", LESSONS / f"{game_id}.json"
    if not path.exists():
        return None
    game = json.loads(path.read_text())
    return {
        **game,
        "jevKey": slug(game.get("jevModel", DEFAULT_MODEL)),
        "openingFens": [check_moves(game["opening"][:count]).fen() for count in range(len(game["opening"]) + 1)],
        "lesson": json.loads(lesson.read_text()) if lesson.exists() else None,
    }
