"""Small client for the System One decision API that Jev is served on.

Works with no key on OpenCode's free Jev lane. Override with env vars:
JEV_URL, JEV_MODEL, JEV_API_KEY, and JEV_PER_MINUTE for services that allow so many calls a minute.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Mapping

from arena.pace import Pace

DEFAULT_URL = "https://opencode.ai/inference/systemone/v1/systemone"
DEFAULT_MODEL = "jev-1.13-free"
TIMEOUT_S = 30
MAX_ATTEMPTS = 4
BACKOFF_S = 1.5
LONG_WAIT_S = 60  # a "retry after" beyond this means the quota is used up, not a busy moment
RETRYABLE = frozenset({408, 429, 500, 502, 503, 504})
_pace = Pace()


class JevError(RuntimeError):
    """Jev could not be reached, or its answer was unusable."""


class JevLimit(JevError):
    """The quota is used up. `wait_s` says how long until it resets."""

    def __init__(self, wait_s: int) -> None:
        super().__init__(f"Jev's quota is used up; it resets in {wait_s // 60 + 1} minutes")
        self.wait_s = wait_s


@dataclass(frozen=True)
class Reply:
    answers: dict[str, Any]
    input_tokens: int
    ms: float = 0.0


def model() -> str:
    return os.getenv("JEV_MODEL", DEFAULT_MODEL)


def slug(name: str) -> str:
    """A model's name in the score files. The default version is plain "jev"; others never share its scores."""
    if name == DEFAULT_MODEL:
        return "jev"
    return "jev_" + re.sub(r"[^a-z0-9.]+", "_", name.lower().split("/")[-1].removeprefix("jev-"))


def _request(state: Any, questions: Mapping[str, Any]) -> urllib.request.Request:
    headers = {"content-type": "application/json", "user-agent": "jev-vs-slm/0.1"}
    key = os.getenv("JEV_API_KEY")
    if key:
        headers["authorization"] = f"Bearer {key}"
    body = {"model": model(), "state": state, "questions": questions}
    return urllib.request.Request(
        os.getenv("JEV_URL", DEFAULT_URL), data=json.dumps(body).encode(), headers=headers
    )


def _wait_seconds(err: urllib.error.HTTPError) -> int:
    value = err.headers.get("retry-after") or ""
    return int(value) if value.isdigit() else 0


def ask(state: Any, questions: Mapping[str, Any]) -> Reply:
    """Send typed questions about `state`; the answers come back keyed by question id."""
    request = _request(state, questions)
    last = "no attempt made"
    for attempt in range(MAX_ATTEMPTS):
        if attempt:
            time.sleep(BACKOFF_S * 2 ** (attempt - 1))
        _pace.wait(int(os.getenv("JEV_PER_MINUTE") or 0))
        started = time.perf_counter()
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
                payload = json.load(response)
        except urllib.error.HTTPError as err:
            if err.code == 429 and _wait_seconds(err) > LONG_WAIT_S:
                raise JevLimit(_wait_seconds(err)) from err
            last = f"HTTP {err.code}: {err.read(300).decode(errors='replace')}"
            if err.code not in RETRYABLE:
                break
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as err:
            last = f"{type(err).__name__}: {err}"
        else:
            answers = payload.get("answers") if isinstance(payload, dict) else None
            if not isinstance(answers, dict) or not set(questions) <= set(answers):
                raise JevError(f"unexpected response: {str(payload)[:300]}")
            tokens = int((payload.get("usage") or {}).get("input_tokens") or 0)
            return Reply(answers, tokens, (time.perf_counter() - started) * 1000)
    raise JevError(f"Jev request failed: {last}")
