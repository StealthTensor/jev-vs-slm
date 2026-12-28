"""Clean endings: a stopped run must never leave a model on the graphics card."""
from __future__ import annotations

import signal
import sys
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Iterable, Iterator

STOPPED = 143  # the usual exit code for "asked to stop"


def exit_cleanly_on_kill() -> None:
    """Turn a plain `kill` into a normal exit, so every `with` block gets to clean up."""
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(STOPPED))


def in_parallel(job: Callable[[Any], Any], items: Iterable[Any], workers: int) -> Iterator[Any]:
    """Like pool.map, but the first failure or a stop also cancels everything still waiting."""
    pool = ThreadPoolExecutor(workers)
    try:
        yield from pool.map(job, items)
    finally:
        pool.shutdown(cancel_futures=True)
