"""Stockfish, used only to judge moves. It never plays and never helps a player."""
from __future__ import annotations

import math
from dataclasses import dataclass

import chess
import chess.engine

from arena.slm import HOME

STOCKFISH = HOME / "bin/stockfish-bin"
MATE_SCORE = 10_000
BLUNDER = 15.0  # points of winning chance thrown away; the same cut-off Lichess uses


def win_percent(centipawns: float) -> float:
    """Lichess's formula: engine score -> chance of winning, 0 to 100."""
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * centipawns)) - 1)


@dataclass(frozen=True)
class Judged:
    """What each legal move is worth to the side to move, as a winning chance."""

    worth: dict[str, float]

    @property
    def best(self) -> float:
        return max(self.worth.values())

    def loss(self, san: str) -> float:
        return self.best - self.worth[san]


class Referee:
    def __init__(self, depth: int = 12) -> None:
        self._limit = chess.engine.Limit(depth=depth)
        self._engine = chess.engine.SimpleEngine.popen_uci(str(STOCKFISH))
        self._engine.configure({"Threads": 1, "Hash": 32})

    def __enter__(self) -> "Referee":
        return self

    def __exit__(self, *_: object) -> None:
        self._engine.quit()

    def judge(self, board: chess.Board) -> Judged:
        lines = self._engine.analyse(board, self._limit, multipv=board.legal_moves.count())
        return Judged({
            board.san(line["pv"][0]): win_percent(line["score"].relative.score(mate_score=MATE_SCORE))
            for line in lines
        })

    def quick_move(self, board: chess.Board, depth: int = 4) -> chess.Move:
        """A fast, decent move. Used to build test positions, never during a match."""
        return self._engine.play(board, chess.engine.Limit(depth=depth)).move

    def white_centipawns(self, board: chess.Board) -> int:
        return self._engine.analyse(board, self._limit)["score"].white().score(mate_score=MATE_SCORE)
