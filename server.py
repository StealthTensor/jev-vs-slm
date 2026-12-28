"""The web page's server. Run: uv run python server.py, then open the address it prints."""
from __future__ import annotations

import argparse
import json
import mimetypes
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from arena.jev_client import JevError, JevLimit
from arena.live import LivePlayers, describe_position, list_games, load_game
from arena.position import STYLES
from arena.running import exit_cleanly_on_kill
from arena.slm import SPECS, SlmError

WEB = (Path(__file__).parent / "web").resolve()
RESULTS = Path(__file__).parent / "results"
MAX_BODY = 64_000
PLAYER_KEYS = {"jev", "random", "greedy", *SPECS}
PLAYERS = LivePlayers()


class BadRequest(ValueError):
    """The page sent something this server does not accept."""


def read_moves(body: dict[str, Any]) -> list[str]:
    moves = body.get("moves")
    if not isinstance(moves, list) or not all(isinstance(m, str) and 4 <= len(m) <= 5 for m in moves):
        raise BadRequest("moves must be a list like ['e2e4']")
    return moves


def pick(body: dict[str, Any], field: str, allowed: set[str], default: str | None = None) -> str:
    value = body.get(field, default)
    if not isinstance(value, str) or value not in allowed:
        raise BadRequest(f"{field} must be one of {sorted(allowed)}")
    return value


def handle_post(path: str, body: dict[str, Any]) -> Any:
    moves = read_moves(body)
    if path == "/api/position":
        return describe_position(moves)
    if path == "/api/move":
        ply = PLAYERS.move(pick(body, "player", PLAYER_KEYS), moves, pick(body, "style", set(STYLES), "described"))
        return {"ply": ply, "position": describe_position([*moves, ply["uci"]])}
    if path == "/api/talk":
        if not moves:
            raise BadRequest("there is no move to talk about yet")
        return {"line": PLAYERS.talk(pick(body, "player", set(SPECS)), moves, str(body.get("opponent", "Jev"))[:20])}
    return None


def handle_get(path: str) -> Any:
    if path == "/api/players":
        return PLAYERS.roster()
    if path == "/api/games":
        return list_games()
    if path == "/api/quality":
        table = RESULTS / "quality.json"
        return json.loads(table.read_text()) if table.exists() else []
    if path.startswith("/api/games/"):
        return load_game(path.removeprefix("/api/games/"))
    return None


class Handler(BaseHTTPRequestHandler):
    server_version = "jev-vs-slm"

    def _send(self, status: int, body: bytes, kind: str) -> None:
        self.send_response(status)
        self.send_header("content-type", kind)
        self.send_header("content-length", str(len(body)))
        self.send_header("cache-control", "no-store")
        self.send_header("x-content-type-options", "nosniff")
        self.send_header("content-security-policy", "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: Any) -> None:
        self._send(status, json.dumps(payload).encode(), "application/json")

    def _is_local(self) -> bool:
        """Refuse other websites that point their own name at this computer."""
        return (self.headers.get("host") or "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost")

    def _file(self, path: str) -> None:
        target = (WEB / (path.lstrip("/") or "index.html")).resolve()
        if not target.is_relative_to(WEB) or not target.is_file():
            self._json(404, {"error": "not found"})
            return
        self._send(200, target.read_bytes(), mimetypes.guess_type(target.name)[0] or "application/octet-stream")

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if not self._is_local():
            self._json(403, {"error": "local use only"})
        elif not path.startswith("/api/"):
            self._file(path)
        else:
            payload = handle_get(path)
            self._json(404 if payload is None else 200, {"error": "not found"} if payload is None else payload)

    def _body(self) -> dict[str, Any]:
        length = int(self.headers.get("content-length") or 0)
        if not 0 < length <= MAX_BODY or self.headers.get_content_type() != "application/json":
            raise BadRequest("send a small JSON body")
        body = json.loads(self.rfile.read(length))
        if not isinstance(body, dict):
            raise BadRequest("send a JSON object")
        return body

    def do_POST(self) -> None:
        if not self._is_local():
            self._json(403, {"error": "local use only"})
            return
        try:
            payload = handle_post(self.path, self._body())
        except JevLimit as err:
            back = time.strftime("%H:%M", time.localtime(time.time() + err.wait_s))
            self._json(503, {"error": f"Jev's free limit is used up. It is back at {back}. Saved games still work."})
        except (JevError, SlmError) as err:
            print(f"{type(err).__name__}: {err}", file=sys.stderr)
            self._json(502, {"error": "The model did not answer. The terminal shows why."})
        except ValueError as err:  # bad input, illegal moves and broken JSON
            self._json(400, {"error": str(err)})
        else:
            self._json(404 if payload is None else 200, {"error": "not found"} if payload is None else payload)

    def log_message(self, *_: Any) -> None:
        """Stay quiet; errors are printed where they happen."""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8123)
    port = parser.parse_args().port
    exit_cleanly_on_kill()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Open http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        PLAYERS.close()


if __name__ == "__main__":
    main()
