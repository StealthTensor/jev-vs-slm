"""Spreads calls out evenly, so a "so many per minute" limit is kept instead of run into."""
from __future__ import annotations

import threading
import time

SLACK = 1.05  # a little slower than allowed, because replies and clocks are never exact


class Pace:
    def __init__(self, clock=time.monotonic, sleep=time.sleep) -> None:
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()
        self._free_at = 0.0

    def wait(self, per_minute: int) -> None:
        """Return when the next call may start. Zero or less means no limit."""
        if per_minute <= 0:
            return
        with self._lock:
            now = self._clock()
            start = max(now, self._free_at)
            self._free_at = start + SLACK * 60 / per_minute
        if start > now:
            self._sleep(start - now)
