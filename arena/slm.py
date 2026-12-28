"""Small language models, run locally through llama.cpp's server."""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chess

from arena.players import Decision, check_style
from arena.position import describe_moves, describe_state, instructions, material

HOME = Path(os.getenv("JEV_VS_SLM_HOME", Path.home() / ".local/share/jev-vs-slm"))
SERVER_BIN = HOME / "bin/llama/llama-server"
CONTEXT_PER_SLOT = 6144
START_TIMEOUT_S = 120
REQUEST_TIMEOUT_S = 120
MOVE_TOKENS = 12
TALK_TOKENS = 40


class SlmError(RuntimeError):
    """The local model could not be started, or did not answer."""


@dataclass(frozen=True)
class SlmSpec:
    key: str
    name: str
    maker: str
    params: str
    filename: str

    @property
    def path(self) -> Path:
        return HOME / "models" / self.filename


SPECS = {
    spec.key: spec
    for spec in (
        SlmSpec("lfm", "LFM3 1.7B", "Liquid AI", "1.7B", "LFM3-1.7B-Q4_K_M.gguf"),
        SlmSpec("gemma", "Gemma 4 E2B", "Google", "2B", "gemma-4-E2B-it-Q4_K_M.gguf"),
        SlmSpec("llama", "Llama 3.2 3B", "Meta", "3B", "Llama-3.2-3B-Instruct-Q4_K_M.gguf"),
        SlmSpec("qwen", "Qwen3.5 4B", "Alibaba", "4B", "Qwen3.5-4B-Q4_K_M.gguf"),
    )
}


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@dataclass(frozen=True)
class Said:
    text: str
    read: int  # tokens
    wrote: int  # tokens


def pick_device() -> list[str]:
    """Choose the graphics card. With an integrated one present, llama.cpp would split across both."""
    chosen = os.getenv("JEV_VS_SLM_DEVICE")
    if not chosen:
        listing = subprocess.run([str(SERVER_BIN), "--list-devices"], capture_output=True, text=True, timeout=20)
        devices = re.findall(r"^\s*(\w+): (.+)$", listing.stdout + listing.stderr, re.MULTILINE)
        chosen = next((key for key, label in devices if re.search("NVIDIA|Radeon RX|Arc", label)), None)
    return ["--device", chosen] if chosen else []


class LlamaServer:
    """One model loaded on the GPU. Use as a context manager so it is always stopped."""

    def __init__(self, spec: SlmSpec, slots: int = 1) -> None:
        self.spec = spec
        self.slots = slots
        self._port = _free_port()
        self._process: subprocess.Popen[bytes] | None = None

    def __enter__(self) -> "LlamaServer":
        for needed in (SERVER_BIN, self.spec.path):
            if not needed.exists():
                raise SlmError(f"missing {needed}; run scripts/setup.sh")
        log = (HOME / f"{self.spec.key}.log").open("wb")
        command = [
            str(SERVER_BIN), "-m", str(self.spec.path), "--host", "127.0.0.1", "--port", str(self._port),
            "-ngl", "99", "-c", str(CONTEXT_PER_SLOT * self.slots), "-np", str(self.slots), "--jinja", "--no-ui", "--cache-ram", "0",
            *pick_device(),
        ]
        with log:
            self._process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        try:
            self._wait_until_ready()
        except BaseException:
            self.stop()
            raise
        return self

    def __exit__(self, *_: object) -> None:
        self.stop()

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def stop(self) -> None:
        if self._process and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()

    def _wait_until_ready(self) -> None:
        deadline = time.monotonic() + START_TIMEOUT_S
        while time.monotonic() < deadline:
            if self._process is None or self._process.poll() is not None:
                raise SlmError(f"{self.spec.name} stopped while loading; see {HOME / (self.spec.key + '.log')}")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self._port}/health", timeout=2):
                    return
            except OSError:
                time.sleep(0.3)
        raise SlmError(f"{self.spec.name} took more than {START_TIMEOUT_S}s to load")

    def chat(self, messages: list[dict[str, str]], max_tokens: int, **options: Any) -> Said:
        body = {
            "messages": messages, "max_tokens": max_tokens, "temperature": 0,
            "chat_template_kwargs": {"enable_thinking": False}, **options,
        }
        request = urllib.request.Request(
            f"http://127.0.0.1:{self._port}/v1/chat/completions",
            data=json.dumps(body).encode(), headers={"content-type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_S) as response:
                payload = json.load(response)
        except urllib.error.HTTPError as err:
            raise SlmError(f"{self.spec.name}: HTTP {err.code} {err.read(300).decode(errors='replace')}") from err
        except OSError as err:
            raise SlmError(f"{self.spec.name}: {err}") from err
        text, usage = payload["choices"][0]["message"].get("content") or "", payload["usage"]
        return Said(text, usage["prompt_tokens"], usage["completion_tokens"])


def move_grammar(sans: list[str]) -> str:
    """A llama.cpp grammar that only lets the model write one of these moves."""
    return "root ::= " + " | ".join(json.dumps(san) for san in sans)


LOOKS_LIKE_A_MOVE = re.compile(r"[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](=?[QRBN])?[+#]?|[O0]-[O0](-[O0])?[+#]?")


def first_word(text: str) -> str:
    """The first word without decoration: '1. **Nf3!** because' -> 'Nf3'"""
    words = re.sub(r"^\s*\d+\.+\s*", "", text.strip().strip("`*\"'")).split()
    return words[0].strip("`*\"'.,:;!?") if words else ""


def read_move(board: chess.Board, text: str) -> str | None:
    """The legal move the model wrote, in standard notation, or None if it is not legal."""
    try:
        move = board.parse_san(first_word(text))
    except ValueError:
        return None
    return board.san(move) if move else None  # "--" parses as passing, which is not a chess move


class SlmPlayer:
    """Asks a small model to write its move.

    First it may write anything. If that is an illegal move, or no move at all, it is
    recorded, and the model must then pick from the legal moves only.
    """

    def __init__(self, server: LlamaServer, style: str = "described", think_tokens: int = 0) -> None:
        self.name = server.spec.name
        self.style = check_style(style)
        self.think_tokens = think_tokens
        self._server = server

    def _messages(self, board: chess.Board, options: dict[str, str]) -> list[dict[str, str]]:
        state = describe_state(board, self.style)
        position = state if isinstance(state, str) else json.dumps(state)
        listing = "\n".join(f"{san}: {text}" for san, text in options.items())
        return [
            {"role": "system", "content": instructions(board)},
            {"role": "user", "content": f"Position: {position}\n\nLegal moves:\n{listing}\n\n"},
        ]

    def _think(self, messages: list[dict[str, str]]) -> Said:
        ask = "Compare the best two or three moves in a few short sentences. Do not list every move."
        return self._server.chat([messages[0], {**messages[1], "content": messages[1]["content"] + ask}],
                                 self.think_tokens)

    def decide(self, board: chess.Board) -> Decision:
        options = describe_moves(board, self.style)
        if not options:
            raise ValueError("the game is over, there is no move to choose")
        started = time.perf_counter()  # after the shared description, which is not the model's work
        base = self._messages(board, options)
        said = [self._think(base)] if self.think_tokens else []
        thought = said[0].text if said else ""
        notes = f"Your notes: {thought}\n\n" if thought else ""
        ask = "Reply with only the move you play, copied exactly from the list."
        messages = [base[0], {**base[1], "content": base[1]["content"] + notes + ask}]
        first = self._server.chat(messages, MOVE_TOKENS, stop=["\n", ":"])
        said, san = [*said, first], read_move(board, first.text)
        failed = first.text.strip()[:60] or "(blank)"
        is_move = bool(LOOKS_LIKE_A_MOVE.fullmatch(first_word(first.text)))
        if san is None:
            forced = self._server.chat(messages, MOVE_TOKENS, grammar=move_grammar(list(options)))
            said, chosen = [*said, forced], read_move(board, forced.text)
            if chosen is None:
                raise SlmError(f"{self.name} produced no legal move: {forced.text[:80]!r}")
        return Decision(
            san or chosen, (time.perf_counter() - started) * 1000, thought=thought,
            illegal=first_word(first.text) if san is None and is_move else "",
            rambled=failed if san is None and not is_move else "",
            tokens_read=sum(part.read for part in said), tokens_written=sum(part.wrote for part in said),
        )

    def trash_talk(self, board: chess.Board, san: str, opponent: str = "Jev") -> str:
        """One line of banter about the move just played. `board` is the position after it."""
        lead = material(board, not board.turn)
        score = "level on material" if lead == 0 else f"{abs(lead)} points {'ahead' if lead > 0 else 'behind'}"
        prompt = (
            f"You are {self.name}, a small, cocky AI chess player in a live match against {opponent}, a rival AI "
            f"that cannot speak and only answers multiple-choice questions. You just played {san}. You are {score}. "
            "Say one funny, playful line of trash talk to it, under 12 words. Reply with the line only."
        )
        said = self._server.chat([{"role": "user", "content": prompt}], TALK_TOKENS, temperature=0.9)
        return re.sub(r"\s+", " ", said.text).strip().strip('"“”*').strip()
