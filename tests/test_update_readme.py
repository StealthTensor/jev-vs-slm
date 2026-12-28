import pytest

from scripts.update_readme import fill, jev_names, match_table, score_table, was_winning


def row(player, blunders, complete=True):
    return {"player": player, "blunders": blunders, "complete": complete, "positions": 200 if complete else 150,
            "loss": 10.0, "low": 9.0, "high": 11.0}


def game(score, shares, fens, reason="threefold repetition"):
    return {"opponent": "qwen", "style": "described", "jevScore": score, "reason": reason, "jevModel": "jev-x",
            "plies": [{"fen": f"{fen} w - - 0 {n}", "jevShare": share} for n, (fen, share) in enumerate(zip(fens, shares))]}


SCRIPTS = [row("careful", 25.3), row("greedy", 51.2), row("random", 58.8)]


def test_an_unfinished_score_says_so_and_each_jev_version_has_a_row():
    rows = [row("jev-described", 53.5), row("jev-facts", 21.6, complete=False), row("jev-fen", 64.5), row("jev_latest_free-facts", 20), *SCRIPTS]
    table = score_table(rows)
    assert "| **Jev 1.13** | 54% | 22% (150 positions) |" in table
    assert "still being scored" in table and "still being scored" not in score_table([row("jev-described", 53.5), *SCRIPTS])
    assert "latest" not in table  # it only has one of the two scores
    assert jev_names({r["player"]: r for r in [*rows, row("jev_latest_free-described", 50)]}) == {"jev": "Jev 1.13", "jev_latest_free": "Jev (latest)"}


def test_matches_are_counted_and_thrown_away_wins_are_named():
    thrown = game(0.5, [0.95, 0.5, 0.5], ["a", "b", "a"])
    lucky = game(0.5, [0.05, 0.5, 0.5], ["a", "b", "a"])
    won = game(1.0, [1.0], ["a"], "checkmate")
    assert was_winning(thrown) and not was_winning(lucky)
    table = match_table([thrown, lucky, won])
    assert "| **All** | **3** | **1** | **2** | **0** |" in table
    assert "2 of the 2 draws" in table and "In 1 of those" in table
    assert "Jev played as `jev-x`. 21 of the 24 games still have to be played." in table


def test_only_the_marked_part_of_the_readme_changes():
    assert fill("a <!-- x --> old <!-- /x --> b", "x", "new") == "a <!-- x -->\nnew\n<!-- /x --> b"
    with pytest.raises(ValueError):
        fill("nothing here", "x", "new")
