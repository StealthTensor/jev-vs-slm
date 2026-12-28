"""The players: Jev, plus two scripted opponents used as yardsticks."""
from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Protocol

import chess

from arena import jev_client
from arena.position import STYLES, VALUE, captured_type, describe_moves, describe_state, instructions, is_safe

MAX_OPTIONS = 64  # API limit for one choice question
MATE_GAIN = 10_000

Ask = Callable[[Any, Mapping[str, Any]], jev_client.Reply]


@dataclass(frozen=True)
class Decision:
    san: str
    latency_ms: float = 0.0
    probabilities: Mapping[str, float] | None = None  # best first; only Jev reports these
    illegal: str = ""  # the illegal move the model tried first, if it did
    rambled: str = ""  # what it said instead of a move, if it did
    thought: str = ""
    tokens_read: int = 0
    tokens_written: int = 0


class Player(Protocol):
    name: str

    def decide(self, board: chess.Board) -> Decision: ...


def check_style(style: str) -> str:
    if style not in STYLES:
        raise ValueError(f"style must be one of {STYLES}, got {style!r}")
    return style


class JevPlayer:
    """Asks Jev one multiple-choice question per move. It only ever sees legal moves."""

    name = "Jev"

    def __init__(self, style: str = "described", ask: Ask = jev_client.ask) -> None:
        self.style = check_style(style)
        self._ask = ask

    def _choose(self, board: chess.Board, options: Mapping[str, str]) -> tuple[dict[str, float], int, float]:
        """Return the options ranked by probability, the tokens read and the time taken."""
        question = {"type": "choice", "instructions": instructions(board), "criteria": dict(options)}
        reply = self._ask(describe_state(board, self.style), {"move": question})
        answer = reply.answers["move"]
        raw = answer.get("probabilities") or {answer.get("choice"): 1.0}
        legal = {san: float(p) for san, p in raw.items() if san in options}
        if not legal:
            raise jev_client.JevError(f"Jev chose none of the legal moves: {str(answer)[:200]}")
        return dict(sorted(legal.items(), key=lambda item: -item[1])), reply.input_tokens, reply.ms

    def _rank(self, board: chess.Board, options: Mapping[str, str]) -> tuple[dict[str, float], int, float]:
        """Rank the options. Above the API limit, the best of each group meet in a final."""
        if len(options) <= MAX_OPTIONS:
            return self._choose(board, options)
        items = list(options.items())
        groups = [dict(items[i : i + MAX_OPTIONS]) for i in range(0, len(items), MAX_OPTIONS)]
        heats = [self._choose(board, group) for group in groups]
        finalists = [san for ranked, _, _ in heats for san in list(ranked)[: MAX_OPTIONS // len(groups)]]
        ranked, tokens, ms = self._choose(board, {san: options[san] for san in finalists})
        return ranked, tokens + sum(heat[1] for heat in heats), ms + sum(heat[2] for heat in heats)

    def decide(self, board: chess.Board) -> Decision:
        options = describe_moves(board, self.style)
        if not options:
            raise ValueError("the game is over, there is no move to choose")
        only_move = ({san: 1.0 for san in options}, 0, 0.0)
        ranked, tokens, ms = only_move if len(options) == 1 else self._rank(board, options)
        return Decision(next(iter(ranked)), ms, ranked, tokens_read=tokens)


class RandomPlayer:
    name = "Random"

    def __init__(self, seed: int = 0) -> None:
        self._rng = random.Random(seed)

    def decide(self, board: chess.Board) -> Decision:
        return Decision(board.san(self._rng.choice(list(board.legal_moves))))


class GreedyPlayer:
    """Mates if it can, else grabs the most valuable piece, else moves at random."""

    name = "Greedy"

    def __init__(self, seed: int = 0) -> None:
        self._rng = random.Random(seed)

    @staticmethod
    def _gain(board: chess.Board, move: chess.Move) -> int:
        after = board.copy(stack=False)
        after.push(move)
        if after.is_checkmate():
            return MATE_GAIN
        captured = captured_type(board, move)
        promoted = VALUE[move.promotion] - VALUE[chess.PAWN] if move.promotion else 0
        return promoted + (VALUE[captured] if captured else 0)

    def _candidates(self, board: chess.Board) -> list[chess.Move]:
        return list(board.legal_moves)

    def equally_good(self, board: chess.Board) -> list[str]:
        """Every move this player likes best. It picks one of them at random."""
        gains = {board.san(move): self._gain(board, move) for move in self._candidates(board)}
        best = max(gains.values())
        return [san for san, gain in gains.items() if gain == best]

    def decide(self, board: chess.Board) -> Decision:
        return Decision(self._rng.choice(self.equally_good(board)))


class CarefulPlayer(GreedyPlayer):
    """Greedy, but only among moves without a warning.

    It reads the same warnings the "facts" style gives the models, so it shows how
    much of a "facts" score comes from this code and how much from the model.
    """

    name = "Careful"

    def _candidates(self, board: chess.Board) -> list[chess.Move]:
        described = describe_moves(board, "facts")
        safe = [board.parse_san(san) for san, text in described.items() if is_safe(text)]
        return safe or list(board.legal_moves)
