import chess
import pytest

from arena.position import check_moves, describe_move, describe_moves, describe_state, is_safe, material, recent_moves


def describe(fen: str, uci: str, style: str = "described") -> str:
    return describe_move(chess.Board(fen), chess.Move.from_uci(uci), style)


def test_every_legal_move_is_offered_once():
    board = chess.Board()
    assert set(describe_moves(board, "described")) == {board.san(m) for m in board.legal_moves}


def test_mate_in_one_is_labelled_checkmate():
    assert "CHECKMATE" in describe("6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1", "d1d8")


def test_capture_check_promotion_and_castling_are_described():
    assert "captures a queen" in describe("3qk3/8/8/8/8/8/8/3RK3 w - - 0 1", "d1d8")
    assert "gives check" in describe("4k3/8/8/8/8/8/8/R3K3 w - - 0 1", "a1a8")
    assert "promotes to a queen" in describe("8/P6k/8/8/8/8/8/K7 w - - 0 1", "a7a8q")
    assert describe("4k3/8/8/8/8/8/8/4K2R w K - 0 1", "e1g1").startswith("castle kingside")


def test_en_passant_counts_as_capturing_a_pawn():
    assert "captures a pawn" in describe("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "e5d6")


def test_only_the_facts_style_gives_warnings():
    fen = "4k3/8/8/3p4/8/8/8/3QK3 w - - 0 1"
    assert "win your queen on e4" not in describe(fen, "d1e2")
    hanging = describe("4k3/8/8/3p4/8/8/8/4K2Q w - - 0 1", "h1e4", "facts")
    assert "win your queen on e4" in hanging
    assert "win your" not in describe("4k3/8/8/3p4/8/8/8/4K2Q w - - 0 1", "h1e4", "described")


def test_facts_style_flags_a_move_that_allows_mate():
    board = chess.Board()
    board.push_san("f3")
    board.push_san("e5")
    assert "BLUNDER" in describe_move(board, board.parse_san("g4"), "facts")


def test_facts_style_flags_stalemate():
    assert "stalemate" in describe("7k/8/6K1/8/8/8/8/5Q2 w - - 0 1", "f1f7", "facts")


@pytest.mark.parametrize("style", ["described", "facts"])
def test_state_names_the_side_to_move(style):
    assert describe_state(chess.Board(), style)["side_to_move"] == "White"
    assert "White to move" in describe_state(chess.Board(), "fen")


def test_recent_moves_and_material():
    board = chess.Board()
    for san in ("e4", "d5", "exd5"):
        board.push_san(san)
    assert recent_moves(board) == "e4 d5 exd5"
    assert material(board, chess.WHITE) == 1
    assert material(board, chess.BLACK) == -1


def test_facts_say_when_a_move_repeats_a_position():
    shuffle = "g1f3 g8f6 f3g1 f6g8".split()
    once = check_moves(shuffle[:3])
    assert "a third time is a draw" in describe_moves(once, "facts")["Ng8"]
    assert "a third time" not in describe_moves(once, "facts")["d5"]
    twice = check_moves([*shuffle, *shuffle[:3]])
    assert "the game is drawn" in describe_moves(twice, "facts")["Ng8"]
    assert "third time" not in describe_moves(twice, "described")["Ng8"]


KNIGHT_TAKES_ON_D5 = "4k3/8/4p3/3{piece}4/8/4N3/8/4K3 w - - 0 1"


@pytest.mark.parametrize("piece, trade", [
    ("q", "a good trade, your knight for a queen"),
    ("b", "an even trade, your knight for a bishop"),
])
def test_a_capture_that_pays_for_itself_is_a_trade_and_not_a_warning(piece, trade):
    text = describe(KNIGHT_TAKES_ON_D5.format(piece=piece), "e3d5", "facts")
    assert trade in text and "win your" not in text
    assert is_safe(text)


def test_a_capture_that_costs_more_than_it_wins_is_still_a_warning():
    text = describe(KNIGHT_TAKES_ON_D5.format(piece="p"), "e3d5", "facts")
    assert "the opponent can then win your knight on d5" in text and "trade" not in text
    assert not is_safe(text)


def test_a_good_trade_does_not_hide_another_piece_in_danger():
    text = describe("4k3/8/4p3/3q4/7p/4N1R1/8/4K3 w - - 0 1", "e3d5", "facts")
    assert "a good trade" in text and "win your rook on g3" in text
    assert not is_safe(text)


def test_a_pawn_that_can_be_taken_en_passant_is_in_danger():
    assert "win your pawn on e4" in describe("4k3/8/8/8/3p4/8/4P3/7K w - - 0 1", "e2e4", "facts")
    assert "win your pawn" not in describe("4k3/8/8/8/3p4/8/4PP2/7K w - - 0 1", "e2e4", "facts")
