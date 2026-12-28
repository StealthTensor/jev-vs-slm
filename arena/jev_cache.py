"""Remembers every Jev answer on disk, so experiments never pay for the same question twice."""
from __future__ import annotations

import hashlib
import json
import math
import threading
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Mapping

from arena import jev_client
from arena.jev_client import JevLimit, Reply
from arena.store import append_row, read_rows

PATH = Path(__file__).parent.parent / "results/jev_answers.jsonl"
SPARE_S = 10
BRIEF_S = 120


class SavedAsk:
    """Same call as jev_client.ask, with a memory.

    When the quota runs out it waits for the reset and carries on. A wait longer than `patience_s`
    raises JevLimit instead, for callers that hold something others need meanwhile.
    """

    def __init__(self, path: Path, ask=jev_client.ask, sleep=time.sleep, patience_s: float = math.inf) -> None:
        self._path = path
        self._ask = ask
        self._sleep = sleep
        self._patience_s = patience_s
        self._lock = threading.Lock()
        self._known: dict[str, Reply] | None = None

    def _load(self) -> dict[str, Reply]:
        if self._known is None:
            self._known = {row["key"]: Reply(**row["reply"]) for row in read_rows(self._path)}
        return self._known

    def _wait_and_ask(self, state: Any, questions: Mapping[str, Any]) -> Reply:
        while True:
            try:
                return self._ask(state, questions)
            except JevLimit as limit:
                if limit.wait_s > self._patience_s:
                    raise
                print(f"{limit}. Waiting.", flush=True)
                self._sleep(limit.wait_s + SPARE_S)

    def __call__(self, state: Any, questions: Mapping[str, Any]) -> Reply:
        key = hashlib.sha256(json.dumps([jev_client.model(), state, questions]).encode()).hexdigest()[:24]
        with self._lock:
            known = self._load().get(key)
        if known:
            return known
        reply = self._wait_and_ask(state, questions)
        with self._lock:
            self._known = {**self._load(), key: reply}
            append_row(self._path, {"key": key, "reply": asdict(reply)})
        return reply


saved_ask = SavedAsk(PATH)
saved_ask_or_stop = SavedAsk(PATH, patience_s=BRIEF_S)
