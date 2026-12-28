import chess
import pytest

from arena.jev_client import JevError, Reply
from arena.players import CarefulPlayer, GreedyPlayer, JevPlayer, RandomPlayer

MANY_MOVES = "R6R/3Q4/1Q4Q1/4Q3/2Q4Q/Q4Q2/pp1Q4/kBNN1KB1 w - - 0 1"  # 218 legal moves


def fake_jev(favourite=None, calls=None):
    def ask(state, questions):
        options = list(questions["move"]["criteria"])
        if calls is not None:
            calls.append(options)
        best = favourite if favourite in options else options[0]
        rest = 0.1 / max(len(options) - 1, 1)
        return Reply({"move": {"choice": best, "probabilities": {o: 0.9 if o == best else rest for o in options}}}, 100)
    return ask


def test_jev_plays_its_most_likely_move():
    decision = JevPlayer(ask=fake_jev("Nf3")).decide(chess.Board())
    assert decision.san == "Nf3"
    assert next(iter(decision.probabilities)) == "Nf3"
    assert decision.tokens_read == 100


def test_jev_is_not_asked_when_only_one_move_is_legal():
    calls = []
    board = chess.Board("7k/8/8/8/8/8/6r1/r6K w - - 0 1")  # the king must take the rook
    assert JevPlayer(ask=fake_jev(calls=calls)).decide(board).san == "Kxg2"
    assert calls == []


def test_more_than_64_moves_are_split_and_the_winners_meet_in_a_final():
    calls = []
    board = chess.Board(MANY_MOVES)
    favourite = board.san(list(board.legal_moves)[-1])
    decision = JevPlayer(ask=fake_jev(favourite, calls)).decide(board)
    assert max(len(options) for options in calls) <= 64
    assert len(calls) == 5
    assert decision.san == favourite
    assert decision.tokens_read == 500


def test_jev_answering_only_with_unknown_moves_is_an_error():
    def ask(state, questions):
        return Reply({"move": {"choice": "Zz9", "probabilities": {"Zz9": 1.0}}}, 1)
    with pytest.raises(JevError):
        JevPlayer(ask=ask).decide(chess.Board())


def test_bad_style_and_finished_game_are_rejected():
    with pytest.raises(ValueError):
        JevPlayer("nope")
    with pytest.raises(ValueError):
        JevPlayer(ask=fake_jev()).decide(chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"))


def test_random_is_repeatable_and_greedy_grabs_material_or_mate():
    board = chess.Board()
    assert RandomPlayer(3).decide(board).san == RandomPlayer(3).decide(board).san
    assert GreedyPlayer().decide(chess.Board("3qk3/8/8/8/8/8/8/3RK3 w - - 0 1")).san == "Rxd8+"
    assert GreedyPlayer().decide(chess.Board("6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1")).san == "Rd8#"


def test_careful_refuses_a_poisoned_capture_that_greedy_takes():
    board = chess.Board("4k3/2p5/3p4/8/8/8/8/3QK3 w - - 0 1")  # Qxd6 loses the queen to cxd6
    assert GreedyPlayer().decide(board).san == "Qxd6"
    assert CarefulPlayer().decide(board).san != "Qxd6"


def test_every_move_a_script_picks_between_is_reported():
    board = chess.Board()
    assert len(GreedyPlayer().equally_good(board)) == 20
    assert {GreedyPlayer(seed).decide(board).san for seed in range(40)} <= set(GreedyPlayer().equally_good(board))
