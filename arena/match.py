"""Plays one game between two players and records everything that happened."""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from datetime import date
from typing import Any, Callable, Iterator

import chess
import chess.pgn

from arena.players import Decision, Player
from arena.position import check_moves

MAX_FULL_MOVES = 100
FIFTY_MOVES = 100  # counted in single moves, fifty for each side


@dataclass(frozen=True)
class Ply:
    number: int
    color: str  # "white" or "black"
    uci: str
    decision: Decision


@dataclass(frozen=True)
class GameRecord:
    white: str
    black: str
    opening: tuple[str, ...]  # UCI moves played before the models take over
    plies: tuple[Ply, ...] = ()
    result: str = "*"
    reason: str = ""

    def to_json(self) -> dict[str, Any]:
        return asdict(self)

    def score_for(self, name: str) -> float | None:
        """1 for a win, 0.5 for a draw, 0 for a loss, None if the game did not finish."""
        if self.result == "*":
            return None
        white_score = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}[self.result]
        return white_score if name == self.white else 1.0 - white_score


def verdict(board: chess.Board) -> tuple[str, str] | None:
    """Result and reason once the game is over by the rules, else None.

    Repetition and the fifty-move rule count once they have happened on the board.
    python-chess's claim_draw also ends games where they merely could happen next.
    """
    outcome = board.outcome()
    if outcome:
        return outcome.result(), outcome.termination.name.lower().replace("_", " ")
    if board.is_repetition(3):
        return "1/2-1/2", "threefold repetition"
    return ("1/2-1/2", "fifty moves") if board.halfmove_clock >= FIFTY_MOVES else None


def play_plies(white: Player, black: Player, board: chess.Board) -> Iterator[Ply]:
    """Yield each move as it is made. `board` is advanced as the game goes on."""
    while verdict(board) is None and board.fullmove_number <= MAX_FULL_MOVES:
        mover, color = (white, "white") if board.turn == chess.WHITE else (black, "black")
        decision = mover.decide(board)
        move = board.parse_san(decision.san)
        ply = Ply(board.ply() + 1, color, move.uci(), decision)
        board.push(move)
        yield ply


def play_game(
    white: Player, black: Player, opening: tuple[str, ...] = (), on_ply: Callable[[Ply], None] | None = None
) -> GameRecord:
    board = check_moves(opening)
    plies = []
    for ply in play_plies(white, black, board):
        plies.append(ply)
        if on_ply:
            on_ply(ply)
    result, reason = verdict(board) or ("*", f"stopped at move {MAX_FULL_MOVES}")
    return GameRecord(white.name, black.name, opening, tuple(plies), result, reason)


def adjudicate(record: GameRecord, white_centipawns: int, margin: int = 300) -> GameRecord:
    """Settle a game that hit the move limit, using the referee's evaluation."""
    if record.result != "*":
        return record
    if abs(white_centipawns) < margin:
        return replace(record, result="1/2-1/2", reason=f"{record.reason}, judged level")
    winner = "1-0" if white_centipawns > 0 else "0-1"
    return replace(record, result=winner, reason=f"{record.reason}, judged won")


def final_board(record: GameRecord) -> chess.Board:
    return check_moves(record.opening + tuple(ply.uci for ply in record.plies))


def to_pgn(record: GameRecord) -> str:
    game = chess.pgn.Game.from_board(final_board(record))
    game.headers.update(
        Event="Jev vs SLMs", Date=date.today().strftime("%Y.%m.%d"), White=record.white, Black=record.black,
        Result=record.result, Termination=record.reason,
    )
    return str(game)
