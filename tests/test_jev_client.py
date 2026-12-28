import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from arena import jev_client

QUESTIONS = {"move": {"type": "choice", "instructions": "", "criteria": {"e4": ""}}}
GOOD = {"answers": {"move": {"choice": "e4"}}, "usage": {"input_tokens": 7}}


@pytest.fixture
def serve(monkeypatch):
    """Run a stand-in Jev that gives these (status, body) replies in order."""
    servers = []

    def start(*replies):
        queue, seen = list(replies), []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["content-length"]))
                seen.append((dict(self.headers), json.loads(body)))
                status, payload, *headers = queue.pop(0)
                self.send_response(status)
                for name, value in headers:
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(json.dumps(payload).encode())

            def log_message(self, *_):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        monkeypatch.setenv("JEV_URL", f"http://127.0.0.1:{server.server_port}/")
        monkeypatch.setattr(jev_client, "BACKOFF_S", 0)
        return seen

    yield start
    for server in servers:
        server.shutdown()


def test_answers_and_tokens_come_back(serve):
    serve((200, GOOD))
    reply = jev_client.ask("state", QUESTIONS)
    assert reply.answers["move"]["choice"] == "e4" and reply.input_tokens == 7


def test_busy_server_is_retried(serve):
    seen = serve((429, {}), (503, {}), (200, GOOD))
    assert jev_client.ask("state", QUESTIONS).input_tokens == 7
    assert len(seen) == 3


def test_a_bad_key_is_not_retried(serve):
    seen = serve((401, {"error": "Missing API key."}))
    with pytest.raises(jev_client.JevError, match="401"):
        jev_client.ask("state", QUESTIONS)
    assert len(seen) == 1


def test_a_reply_without_answers_is_an_error(serve):
    serve((200, {"hello": 1}))
    with pytest.raises(jev_client.JevError, match="unexpected"):
        jev_client.ask("state", QUESTIONS)


def test_the_key_is_only_sent_when_set(serve, monkeypatch):
    monkeypatch.delenv("JEV_API_KEY", raising=False)
    seen = serve((200, GOOD), (200, GOOD))
    jev_client.ask("state", QUESTIONS)
    monkeypatch.setenv("JEV_API_KEY", "test-key")
    jev_client.ask("state", QUESTIONS)
    headers = [{k.lower(): v for k, v in h.items()} for h, _ in seen]
    assert "authorization" not in headers[0] and headers[1]["authorization"] == "Bearer test-key"


def test_a_used_up_quota_is_reported_and_not_retried(serve):
    seen = serve((429, {}, ("retry-after", "4219")))
    with pytest.raises(jev_client.JevLimit) as caught:
        jev_client.ask("state", QUESTIONS)
    assert caught.value.wait_s == 4219 and len(seen) == 1
