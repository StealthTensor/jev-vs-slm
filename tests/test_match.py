import io

import chess
import chess.pgn
import pytest

from arena.match import adjudicate, final_board, play_game, to_pgn, verdict
from arena.players import Decision, RandomPlayer
from arena.referee import win_percent


class Scripted:
    def __init__(self, name, *moves):
        self.name = name
        self._moves = iter(moves)

    def decide(self, board):
        return Decision(next(self._moves), 5.0)


def fools_mate():
    return play_game(Scripted("A", "f3", "g4"), Scripted("B", "e5", "Qh4#"))


def test_checkmate_ends_the_game_and_scores_it():
    record = fools_mate()
    assert (record.result, record.reason) == ("0-1", "checkmate")
    assert (record.score_for("A"), record.score_for("B")) == (0.0, 1.0)
    assert [ply.color for ply in record.plies] == ["white", "black", "white", "black"]


def test_pgn_can_be_read_back():
    record = fools_mate()
    game = chess.pgn.read_game(io.StringIO(to_pgn(record)))
    assert game.headers["Result"] == "0-1"
    assert game.end().board().fen() == final_board(record).fen()


def test_an_opening_is_played_first_and_must_be_legal():
    record = play_game(RandomPlayer(1), Scripted("B"), ("f2f3", "e7e5", "g2g4", "d8h4"))
    assert record.plies == () and record.result == "0-1"
    with pytest.raises(ValueError):
        play_game(RandomPlayer(1), RandomPlayer(2), ("e2e5",))


def test_every_move_is_reported_as_it_happens():
    seen = []
    play_game(Scripted("A", "f3", "g4"), Scripted("B", "e5", "Qh4#"), on_ply=seen.append)
    assert [ply.decision.san for ply in seen] == ["f3", "e5", "g4", "Qh4#"]


@pytest.mark.parametrize("score,expected", [(500, "1-0"), (-500, "0-1"), (50, "1/2-1/2")])
def test_unfinished_games_are_settled_by_the_referee(score, expected):
    from arena.match import GameRecord
    record = GameRecord("A", "B", (), (), "*", "stopped at move 100")
    assert record.score_for("A") is None
    assert adjudicate(record, score).result == expected
    assert adjudicate(fools_mate(), score).result == "0-1"


def test_win_percent_is_even_at_zero_and_symmetric():
    assert win_percent(0) == 50
    assert round(win_percent(300) + win_percent(-300), 6) == 100


def test_a_repetition_that_has_not_happened_yet_is_not_a_draw():
    board = chess.Board("7k/8/8/8/8/8/8/Q5K1 b - - 0 1")
    for uci in "h8g8 a1a2 g8h8 a2a1 h8g8 a1a2 g8h8".split():
        board.push_uci(uci)
    assert verdict(board) is None  # White is a queen up and may still play something else
    board.push_uci("a2a1")
    assert verdict(board) == ("1/2-1/2", "threefold repetition")


def test_fifty_quiet_moves_each_are_a_draw():
    assert verdict(chess.Board("7k/8/8/8/8/8/8/Q5K1 b - - 99 80")) is None
    assert verdict(chess.Board("7k/8/8/8/8/8/8/Q5K1 b - - 100 80")) == ("1/2-1/2", "fifty moves")
