"""Describes a chess position and its legal moves in words.

Jev and the language models are given exactly the same words, so a match
compares the models and not the prompts.
"""
from __future__ import annotations

from typing import Any, Sequence

import chess

HISTORY_PLIES = 12
STYLES = ("fen", "described", "facts")
VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}
INSTRUCTIONS = (
    "You are a chess grandmaster playing {side}. Choose the strongest legal move for {side}. "
    "Prefer checkmate, then winning material, then keeping your own pieces safe, "
    "then development, king safety and control of the centre."
)


MAX_PLIES = 1000


def check_moves(moves: Sequence[str]) -> chess.Board:
    """Replay UCI moves from the start. Raises ValueError if any of them is not legal."""
    if len(moves) > MAX_PLIES:
        raise ValueError(f"more than {MAX_PLIES} moves")
    board = chess.Board()
    for uci in moves:
        board.push(board.parse_uci(uci))
    return board


def side_name(color: chess.Color) -> str:
    return "White" if color == chess.WHITE else "Black"


def instructions(board: chess.Board) -> str:
    return INSTRUCTIONS.format(side=side_name(board.turn))


def material(board: chess.Board, color: chess.Color) -> int:
    """Material lead of `color`, in pawns."""
    return sum(
        VALUE[piece.piece_type] * (1 if piece.color == color else -1)
        for piece in board.piece_map().values()
        if piece.piece_type != chess.KING
    )


def _pieces(board: chess.Board, color: chess.Color) -> dict[str, list[str]]:
    return {
        chess.piece_name(kind): [chess.square_name(s) for s in board.pieces(kind, color)]
        for kind in reversed(chess.PIECE_TYPES)
        if board.pieces(kind, color)
    }


def recent_moves(board: chess.Board) -> str:
    replay = board.root()
    sans = []
    for move in board.move_stack:
        sans.append(replay.san(move))
        replay.push(move)
    return " ".join(sans[-HISTORY_PLIES:])


def describe_state(board: chess.Board, style: str) -> Any:
    side = side_name(board.turn)
    if style == "fen":
        return f"Chess. {side} to move. FEN: {board.fen()}"
    return {
        "game": "chess",
        "side_to_move": side,
        "in_check": board.is_check(),
        "fen": board.fen(),
        "white_pieces": _pieces(board, chess.WHITE),
        "black_pieces": _pieces(board, chess.BLACK),
        "recent_moves": recent_moves(board),
    }


def captured_type(board: chess.Board, move: chess.Move) -> chess.PieceType | None:
    if board.is_en_passant(move):
        return chess.PAWN
    return board.piece_type_at(move.to_square) if board.is_capture(move) else None


def _is_mate(board: chess.Board, move: chess.Move) -> bool:
    if not board.gives_check(move):
        return False
    after = board.copy(stack=False)
    after.push(move)
    return after.is_checkmate()


def _captured_square(board: chess.Board, move: chess.Move) -> chess.Square:
    """Where the captured piece stands: beside the pawn for en passant, otherwise where the move ends."""
    if board.is_en_passant(move):
        return chess.square(chess.square_file(move.to_square), chess.square_rank(move.from_square))
    return move.to_square


def _can_be_won(after: chess.Board, square: chess.Square) -> bool:
    """Can the side to move win the piece on `square` in one simple capture?"""
    piece = after.piece_at(square)
    if piece is None:
        return False
    captures = [move for move in after.legal_moves if _captured_square(after, move) == square]
    return any(
        VALUE[after.piece_type_at(move.from_square)] < VALUE[piece.piece_type]
        or not after.is_attacked_by(piece.color, move.to_square)
        for move in captures
    )


def _trade(board: chess.Board, move: chess.Move) -> str | None:
    """Names a capture that wins at least as much as the capturing piece is worth."""
    captured, mover = captured_type(board, move), board.piece_type_at(move.from_square)
    if captured is None or VALUE[captured] < VALUE[mover]:
        return None
    kind = "a good" if VALUE[captured] > VALUE[mover] else "an even"
    return f"{kind} trade, your {chess.piece_name(mover)} for a {chess.piece_name(captured)}"


def _warnings(board: chess.Board, move: chess.Move) -> list[str]:
    """One-move lookahead done by this code, not by the model. Only used by the "facts" style."""
    after = board.copy(stack=False)
    after.push(move)
    if after.is_checkmate():
        return []
    if after.is_stalemate():
        return ["stalemate, the game is drawn"]
    mated = any(_is_mate(after, reply) for reply in after.legal_moves)
    in_danger = [
        square for square, piece in after.piece_map().items()
        if piece.color == board.turn and piece.piece_type != chess.KING and _can_be_won(after, square)
    ]
    trade = _trade(board, move) if move.to_square in in_danger else None
    hanging = [
        f"{chess.piece_name(after.piece_type_at(square))} on {chess.square_name(square)}"
        for square in in_danger if not (trade and square == move.to_square)
    ]
    danger = ["BLUNDER: allows the opponent checkmate next move"] if mated else []
    loss = f"the opponent can then win your {', '.join(hanging)}" if hanging else SAFE
    return [*danger, *([trade] if trade else []), loss]


def _repeats(board: chess.Board, move: chess.Move) -> list[str]:
    """Says when a move goes back to an earlier position, which nobody can see from the board alone."""
    after = board.copy()
    after.push(move)
    if after.is_repetition(3):
        return ["repeats the position a third time, the game is drawn"]
    return ["goes back to an earlier position, a third time is a draw"] if after.is_repetition(2) else []


SAFE = "leaves nothing hanging"


def is_safe(description: str) -> bool:
    """Does a "facts" description carry no warning?"""
    return SAFE in description and "BLUNDER" not in description or "CHECKMATE" in description


def describe_move(board: chess.Board, move: chess.Move, style: str) -> str:
    origin, target = chess.square_name(move.from_square), chess.square_name(move.to_square)
    if style == "fen":
        return f"{origin} to {target}"
    if board.is_castling(move):
        parts = ["castle kingside" if board.is_kingside_castling(move) else "castle queenside"]
    else:
        parts = [f"{chess.piece_name(board.piece_type_at(move.from_square))} from {origin} to {target}"]
    captured = captured_type(board, move)
    if captured:
        parts.append(f"captures a {chess.piece_name(captured)}")
    if move.promotion:
        parts.append(f"promotes to a {chess.piece_name(move.promotion)}")
    if _is_mate(board, move):
        parts.append("CHECKMATE, wins the game")
    elif board.gives_check(move):
        parts.append("gives check")
    return "; ".join([*parts, *(_warnings(board, move) + _repeats(board, move) if style == "facts" else [])])


def describe_moves(board: chess.Board, style: str) -> dict[str, str]:
    """Every legal move in chess notation, mapped to its description."""
    return {board.san(move): describe_move(board, move, style) for move in board.legal_moves}
