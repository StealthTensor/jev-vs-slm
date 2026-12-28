import chess
import pytest

from arena.slm import SPECS, Said, SlmError, SlmPlayer, move_grammar, read_move


class FakeServer:
    spec = SPECS["qwen"]

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def chat(self, messages, max_tokens, **options):
        self.calls.append((messages, max_tokens, options))
        return Said(self.replies.pop(0), 100, 3)


@pytest.mark.parametrize("text,expected", [
    ("Nf3", "Nf3"), (" **Nf3**: a good move", "Nf3"), ("1. e4", "e4"), ("`d4`.", "d4"),
    ("Nf3!", "Nf3"), ("e4!?", "e4"),
    ("Ke2", None), ("", None), ("I would play Nf3", None), ("--", None), ("Z0", None), ("0000", None),
])
def test_read_move(text, expected):
    assert read_move(chess.Board(), text) == expected


def test_a_legal_first_answer_is_used_as_is():
    server = FakeServer("e4")
    decision = SlmPlayer(server).decide(chess.Board())
    assert (decision.san, decision.illegal, decision.rambled, len(server.calls)) == ("e4", "", "", 1)


def test_an_illegal_answer_is_recorded_and_then_forced_to_be_legal():
    server = FakeServer("Ke2", "Nf3")
    decision = SlmPlayer(server).decide(chess.Board())
    assert decision.san == "Nf3"
    assert (decision.illegal, decision.rambled) == ("Ke2", "")
    assert '"Nf3"' in server.calls[1][2]["grammar"]


def test_thinking_is_passed_on_to_the_move_question():
    server = FakeServer("Control the centre.", "e4")
    decision = SlmPlayer(server, think_tokens=50).decide(chess.Board())
    assert decision.thought == "Control the centre."
    assert server.calls[0][1] == 50
    assert "Control the centre." in server.calls[1][0][1]["content"]
    assert (decision.tokens_read, decision.tokens_written) == (200, 6)


def test_no_legal_move_even_when_forced_is_an_error():
    with pytest.raises(SlmError):
        SlmPlayer(FakeServer("nope", "nope")).decide(chess.Board())


def test_grammar_quotes_every_move():
    assert move_grammar(["e4", "O-O"]) == 'root ::= "e4" | "O-O"'


def test_trash_talk_is_one_clean_line():
    board = chess.Board()
    board.push_san("e4")
    assert SlmPlayer(FakeServer('"Hello\n there!"')).trash_talk(board, "e4") == "Hello there!"


def test_talking_instead_of_moving_is_not_called_an_illegal_move():
    decision = SlmPlayer(FakeServer("From the position, White has", "e4")).decide(chess.Board())
    assert (decision.illegal, decision.rambled) == ("", "From the position, White has")
