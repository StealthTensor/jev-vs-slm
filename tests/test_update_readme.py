import pytest

from scripts.update_readme import fill, jev_names, match_table, score_table, was_winning


def row(player, blunders, complete=True):
    return {"player": player, "blunders": blunders, "complete": complete, "positions": 200 if complete else 150,
            "loss": 10.0, "low": 9.0, "high": 11.0}


def game(score, shares, fens, reason="threefold repetition"):
    return {"opponent": "qwen", "style": "described", "jevScore": score, "reason": reason, "jevModel": "jev-x",
            "plies": [{"fen": f"{fen} w - - 0 {n}", "jevShare": share} for n, (fen, share) in enumerate(zip(fens, shares))]}


SCRIPTS = [row("careful", 25.3), row("greedy", 51.2), row("random", 58.8)]


def test_only_finished_jev_versions_get_a_row_and_the_others_are_described_below():
    latest = [row("jev_latest_free-described", 52.5), row("jev_latest_free-facts", 22.5)]
    older = [row("jev-described", 53.5), row("jev-facts", 21.6, complete=False), row("jev-fen", 64.5)]
    table = score_table([*latest, *older, *SCRIPTS])
    assert "| **Jev (latest)** | 53% | 23% |" in table
    assert "| **Jev 1.13**" not in table
    assert ("Jev 1.13, tried first, scored 54% with the plain question and 22% with one more line. "
            "Its free quota ran out with 150 of the 200 positions scored with one more line.") in table
    assert "Jev 1.13" not in score_table([*latest, *SCRIPTS])
    assert "| **Jev 1.13** | 54% | 20% |" in score_table([row("jev-described", 53.5), row("jev-facts", 20.0), *SCRIPTS])
    assert jev_names({r["player"]: r for r in [*latest, *older]}) == {"jev": "Jev 1.13", "jev_latest_free": "Jev (latest)"}


def test_a_small_model_that_is_not_finished_says_so():
    rows = [row("qwen-described", 57.5), row("qwen-facts", 36.5, complete=False), *SCRIPTS]
    assert "| **Qwen3.5 4B** | 58% | 37% (150 positions) |" in score_table(rows)
    assert "still being scored" in score_table(rows) and "still being scored" not in score_table(SCRIPTS)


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
