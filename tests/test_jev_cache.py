import pytest

from arena.jev_cache import SPARE_S, SavedAsk
from arena.jev_client import JevLimit, Reply

QUESTION = {"move": {"type": "choice"}}


def test_the_same_question_is_only_asked_once_even_after_a_restart(tmp_path):
    asked = []

    def ask(state, questions):
        asked.append(state)
        return Reply({"move": {"choice": state}}, 5, 12.0)

    first = SavedAsk(tmp_path / "a.jsonl", ask)
    assert first("one", QUESTION) == first("one", QUESTION)
    assert first("two", QUESTION).answers["move"]["choice"] == "two"
    assert SavedAsk(tmp_path / "a.jsonl", ask)("one", QUESTION).ms == 12.0
    assert asked == ["one", "two"]


def test_it_waits_for_the_quota_to_reset(tmp_path):
    outcomes, slept = [JevLimit(300), Reply({}, 1)], []

    def ask(state, questions):
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    assert SavedAsk(tmp_path / "a.jsonl", ask, slept.append)("x", QUESTION).input_tokens == 1
    assert slept == [300 + SPARE_S]


def test_an_impatient_caller_gets_the_limit_at_once(tmp_path):
    def ask(state, questions):
        raise JevLimit(300)

    with pytest.raises(JevLimit):
        SavedAsk(tmp_path / "a.jsonl", ask, patience_s=120)("x", QUESTION)


def test_an_impatient_caller_still_sits_out_a_short_wait(tmp_path):
    outcomes, slept = [JevLimit(61), Reply({}, 1)], []

    def ask(state, questions):
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    assert SavedAsk(tmp_path / "a.jsonl", ask, slept.append, patience_s=120)("x", QUESTION).input_tokens == 1
    assert slept == [61 + SPARE_S]


def test_another_jev_version_is_asked_again(tmp_path, monkeypatch):
    asked = []

    def ask(state, questions):
        asked.append(state)
        return Reply({}, 1)

    saved = SavedAsk(tmp_path / "a.jsonl", ask)
    saved("x", QUESTION)
    monkeypatch.setenv("JEV_MODEL", "jev-latest:free")
    saved("x", QUESTION)
    assert asked == ["x", "x"]
