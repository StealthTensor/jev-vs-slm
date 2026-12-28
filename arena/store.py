"""Saves results so that a run can be killed at any moment and picked up again."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def write_json(path: Path, payload: Any, indent: int | None = None) -> None:
    """Replace the file in one step, so nobody ever reads half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(".tmp")
    draft.write_text(json.dumps(payload, indent=indent))
    os.replace(draft, path)


def read_rows(path: Path) -> list[dict[str, Any]]:
    """Read a file with one JSON object per line. A last line cut short by a kill is dropped."""
    if not path.exists():
        return []
    text = path.read_text()
    whole, _, cut = text.rpartition("\n")
    if cut:
        path.write_text(whole + "\n" if whole else "")
    return [json.loads(line) for line in whole.splitlines()]


def append_row(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as out:
        out.write(json.dumps(row) + "\n")
