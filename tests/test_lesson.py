import pytest

from arena.players import Decision
from scripts.lesson import teach, worst_move

OPENING = "e2e4 c7c5 g1f3 d7d6 d2d4 c5d4 f3d4 g8f6 f1b5".split()


class Always:
    def __init__(self, *sans):
        self.sans = list(sans)

    def decide(self, board):
        return Decision(self.sans.pop(0) if len(self.sans) > 1 else self.sans[0], 1.0)


def game(*plies):
    return {"opening": OPENING, "plies": [{"by": by, "uci": uci, "san": san, "loss": loss, "blunder": loss >= 15}
                                          for by, uci, san, loss in plies]}


def test_it_picks_the_small_models_costliest_blunder():
    record = game(("slm", "d8d7", "Qd7", 46.8), ("jev", "b5d7", "Bxd7+", 90), ("slm", "e8d7", "Kxd7", 20))
    assert worst_move(record) == 0
    with pytest.raises(ValueError):
        worst_move(game(("jev", "d8d7", "Qd7", 50)))


def test_the_clip_shows_the_exact_words_and_the_new_answer():
    lesson = teach(game(("slm", "d8d7", "Qd7", 46.8)), Always("Qd7"), Always("Bd7"))
    assert lesson["told"] == "queen from d8 to d7"
    assert lesson["added"] == "the opponent can then win your queen on d7"
    assert (lesson["piece"], lesson["insteadPiece"], lesson["insteadUci"]) == ("queen", "bishop", "c8d7")
    assert lesson["isSteady"] is True


def test_an_answer_that_changes_each_time_is_not_steady():
    lesson = teach(game(("slm", "d8d7", "Qd7", 46.8)), Always("Qd7"), Always("Bd7", "Nc6", "Bd7"))
    assert lesson["isSteady"] is False
