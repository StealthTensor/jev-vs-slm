"""Writes the result tables in README.md from results/, so no number there is typed by hand.

Usage: uv run python -m scripts.update_readme
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from arena.jev_client import DEFAULT_MODEL, slug
from arena.live import GAMES

ROOT = Path(__file__).parent.parent
README = ROOT / "README.md"
WINNING = 0.85
GAMES_EACH = 6  # three openings, both colours
SMALL = {"qwen": "Qwen3.5 4B", "gemma": "Gemma 4 E2B", "llama": "Llama 3.2 3B", "lfm": "LFM3 1.7B"}
SCRIPTS = {"careful": "*Script: biggest capture that the extra line calls safe*", "greedy": "*Script: biggest capture*", "random": "*Random moves*"}


def load_games() -> list[dict[str, Any]]:
    return [json.loads(path.read_text()) for path in sorted(GAMES.glob("*.json"))]


def jev_names(scores: dict[str, Any]) -> dict[str, str]:
    """Every Jev version that has scores for both questions"""
    keys = sorted({name.rsplit("-", 1)[0] for name in scores if name.startswith("jev")})
    label = {slug(DEFAULT_MODEL): "Jev 1.13", "jev_latest_free": "Jev (latest)"}
    return {key: label.get(key, key) for key in keys if f"{key}-described" in scores and f"{key}-facts" in scores}


def percent(row: dict[str, Any] | None) -> str:
    if row is None:
        return ""
    return f"{math.floor(row['blunders'] + 0.5)}%" + ("" if row["complete"] else f" ({row['positions']} positions)")


def lost(row: dict[str, Any] | None) -> str:
    return "" if row is None else f"{row['loss']:.1f} ({row['low']:.1f} to {row['high']:.1f})"


def older_note(name: str, plain: dict[str, Any], extra: dict[str, Any]) -> str:
    """One sentence about a Jev version that can't be finished, so it gets no row"""
    return (f"{name}, tried first, scored {percent({**plain, 'complete': True})} with the plain question and "
            f"{percent({**extra, 'complete': True})} with one more line. Its free quota ran out with {extra['positions']} of the "
            f"{plain['positions']} positions scored with one more line.")


def score_table(rows: list[dict[str, Any]]) -> str:
    scores = {row["player"]: row for row in rows}
    versions = jev_names(scores)
    finished = {key: name for key, name in versions.items() if scores[f"{key}-described"]["complete"] and scores[f"{key}-facts"]["complete"]}
    lines = [
        "| Player | Blunders, plain | Blunders, one more line | Winning chance lost per move, plain | Winning chance lost, one more line |",
        "|---|---:|---:|---:|---:|",
    ]
    for key, name in {**finished, **SMALL}.items():
        plain, extra = scores.get(f"{key}-described"), scores.get(f"{key}-facts")
        lines.append(f"| **{name}** | {percent(plain)} | {percent(extra)} | {lost(plain)} | {lost(extra)} |")
    for key, name in SCRIPTS.items():
        cells = (scores[key], None) if key != "careful" else (None, scores[key])
        lines.append(f"| {name} | {percent(cells[0])} | {percent(cells[1])} | {lost(cells[0])} | {lost(cells[1])} |")
    notes = [older_note(name, scores[f"{key}-described"], scores[f"{key}-facts"]) for key, name in versions.items() if key not in finished]
    if any(not row["complete"] for row in rows if not row["player"].startswith("jev")):
        notes = [*notes, "Rows that name fewer than 200 positions are still being scored."]
    return "\n".join(["\n".join(lines), *(f"\n{note}" for note in notes)])


def was_winning(game: dict[str, Any]) -> bool:
    """Was Jev clearly winning when the position that ended up repeated came up for the first time?"""
    seen = [" ".join(ply["fen"].split()[:4]) for ply in game["plies"]]
    return game["plies"][seen.index(seen[-1])]["jevShare"] >= WINNING


def match_table(games: list[dict[str, Any]]) -> str:
    lines = ["| Opponent | Games | Jev won | Drawn | Jev lost |", "|---|---:|---:|---:|---:|"]
    count = lambda group, score: sum(game["jevScore"] == score for game in group)  # noqa: E731
    for key, name in SMALL.items():
        group = [game for game in games if game["opponent"] == key and game["style"] == "described"]
        lines.append(f"| {name} | {len(group)} | {count(group, 1.0)} | {count(group, 0.5)} | {count(group, 0.0)} |")
    plain = [game for game in games if game["style"] == "described"]
    lines.append(f"| **All** | **{len(plain)}** | **{count(plain, 1.0)}** | **{count(plain, 0.5)}** | **{count(plain, 0.0)}** |")
    repeated = [game for game in plain if game["reason"] == "threefold repetition"]
    winning = sum(map(was_winning, repeated))
    versions = ", ".join(f"`{name}`" for name in sorted({game["jevModel"] for game in plain}))
    missing = GAMES_EACH * len(SMALL) - len(plain)
    gap = f" {missing} of the {GAMES_EACH * len(SMALL)} games still {'has' if missing == 1 else 'have'} to be played." if missing else ""
    return "\n".join(lines) + (
        f"\n\nJev played as {versions}.{gap} {len(repeated)} of the {count(plain, 0.5)} draws were the same position three times. In {winning} of those, Jev had "
        f"at least an {WINNING:.0%} chance of winning when it started going in circles. Nobody had told either side that it was repeating moves."
    )


def fill(text: str, name: str, content: str) -> str:
    pattern = re.compile(rf"(<!-- {name} -->).*?(<!-- /{name} -->)", re.DOTALL)
    if not pattern.search(text):
        raise ValueError(f"README.md has no {name} section")
    return pattern.sub(lambda found: f"{found[1]}\n{content}\n{found[2]}", text)


def main() -> None:
    text = README.read_text()
    text = fill(text, "scores", score_table(json.loads((ROOT / "results/quality.json").read_text())))
    README.write_text(fill(text, "matches", match_table(load_games())))


if __name__ == "__main__":
    main()
