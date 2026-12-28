import json

import pytest

from arena.position import check_moves
from scripts import quality


@pytest.fixture
def small_set(tmp_path, monkeypatch):
    """Two positions with made-up values: e4 is best, d4 loses 10, everything else loses 40."""
    positions = []
    for moves in ([], ["e2e4", "e7e5"]):
        board = check_moves(moves)
        positions.append({"moves": moves, "worth": {board.san(m): 20.0 for m in board.legal_moves}})
    positions[0]["worth"] |= {"e4": 60.0, "d4": 50.0}
    positions[1]["worth"] |= {"Nf3": 60.0}
    (tmp_path / "positions.json").write_text(json.dumps(positions))
    monkeypatch.setattr(quality, "RESULTS", tmp_path)
    monkeypatch.setattr(quality, "ANSWERS", tmp_path / "answers")
    quality.load_positions.cache_clear()
    quality.question_id.cache_clear()
    yield tmp_path
    quality.load_positions.cache_clear()
    quality.question_id.cache_clear()


def save(folder, *rows):
    path = folder / "answers/jev-described.jsonl"
    path.parent.mkdir(exist_ok=True)
    blank = {"ms": 700, "p": 0.5, "illegal": "", "rambled": "", "read": 10, "wrote": 0}
    path.write_text("".join(json.dumps({**blank, **row}) + "\n" for row in rows))


def row(position, san, style="described"):
    return {"position": position, "san": san, "question": quality.question_id(position, style)}


def test_loss_blunders_and_best_moves(small_set):
    save(small_set, row(0, "d4"), row(1, "a3"))
    result = next(r for r in quality.table() if r["player"] == "jev-described")
    assert (result["loss"], result["blunders"], result["best_move"]) == (25.0, 50.0, 0.0)
    assert result["complete"] is True


def test_answers_to_an_older_prompt_do_not_count(small_set):
    save(small_set, row(0, "e4"), {**row(1, "Nf3"), "question": "old"})
    result = next(r for r in quality.table() if r["player"] == "jev-described")
    assert result["positions"] == 1 and result["complete"] is False


def test_yardsticks_average_over_ties(small_set):
    greedy = next(r for r in quality.table() if r["player"] == "greedy")
    # position 0: twenty equal moves; losses 0, 10 and eighteen times 40
    first = (0 + 10 + 18 * 40) / 20
    second_moves = len(json.loads((small_set / "positions.json").read_text())[1]["worth"])
    second = 40 * (second_moves - 1) / second_moves
    assert greedy["loss"] == pytest.approx((first + second) / 2, abs=0.01)


def test_each_jev_version_has_its_own_answers_file(monkeypatch):
    monkeypatch.delenv("JEV_MODEL", raising=False)
    assert quality.player_name("jev", "facts", 0) == "jev-facts"
    monkeypatch.setenv("JEV_MODEL", "jev-latest:free")
    assert quality.player_name("jev", "facts", 0) == "jev_latest_free-facts"
    monkeypatch.setenv("JEV_MODEL", "typesafe-ai/jev-1.16.0")
    assert quality.player_name("jev", "facts", 0) == "jev_1.16.0-facts"
    assert quality.player_name("qwen", "described", 160) == "qwen-described-think160"
