import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import server
from arena import live
from arena.live import LivePlayers, describe_position, load_game


def test_position_lists_legal_moves_and_checks():
    view = describe_position(["e2e4"])
    assert view["turn"] == "black" and view["legal"]["e7e5"] == "e5" and view["result"] is None
    mated = describe_position(["f2f3", "e7e5", "g2g4", "d8h4"])
    assert (mated["result"], mated["reason"], mated["legal"], mated["check"]) == ("0-1", "checkmate", {}, "e1")


def test_illegal_history_is_rejected():
    with pytest.raises(ValueError):
        describe_position(["e2e5"])
    with pytest.raises(ValueError):
        describe_position(["g1f3", "g8f6", "f3g1", "f6g8"] * 300)


def test_scripted_players_can_move_live():
    ply = LivePlayers().move("random", ["e2e4"], "described")
    assert ply["uci"] in describe_position(["e2e4"])["legal"] and ply["options"] == []


def test_saved_games_are_only_read_from_their_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(live, "GAMES", tmp_path / "games")
    monkeypatch.setattr(live, "LESSONS", tmp_path / "lessons")
    (tmp_path / "games").mkdir()
    (tmp_path / "secret.json").write_text("{}")
    (tmp_path / "games/a-1.json").write_text('{"id": "a-1", "opening": ["e2e4"], "jevModel": "jev-latest:free"}')
    game = load_game("a-1")
    assert (game["id"], game["jevKey"], game["lesson"]) == ("a-1", "jev_latest_free", None)
    assert [fen.split()[0] for fen in game["openingFens"]] == [
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR", "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR"]
    assert load_game("../secret") is None and load_game("nope") is None


@pytest.fixture
def address():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


def call(url, body=None, **headers):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data, {"content-type": "application/json", **headers})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as err:
        return err.code, err.read()


def test_the_page_and_a_move_are_served(address):
    assert b"Jev vs SLMs" in call(address + "/")[1]
    status, body = call(address + "/api/move", {"player": "greedy", "moves": ["e2e4", "d7d5"]})
    assert status == 200 and json.loads(body)["ply"]["san"] == "exd5"


@pytest.mark.parametrize("path,body,headers,expected", [
    ("/api/players", None, {"host": "evil.example"}, 403),
    ("/api/move", {"player": "jev", "moves": []}, {"host": "evil.example"}, 403),
    ("/api/move", {"player": "jev", "moves": []}, {"content-type": "text/plain"}, 400),
    ("/api/move", {"player": "greedy", "moves": []}, {"content-type": "text/plain;x=application/json"}, 400),
    ("/api/move", {"player": "nobody", "moves": []}, {}, 400),
    ("/api/move", {"player": "greedy", "moves": "e2e4"}, {}, 400),
    ("/api/move", {"player": "greedy", "moves": [], "style": "x"}, {}, 400),
    ("/api/position", ["e2e4"], {}, 400),
    ("/api/talk", {"player": "qwen", "moves": []}, {}, 400),
    ("/api/nothing", {"moves": []}, {}, 404),
    ("/%2e%2e/server.py", None, {}, 404),
    ("/../server.py", None, {}, 404),
])
def test_bad_requests_are_refused(address, path, body, headers, expected):
    assert call(address + path, body, **headers)[0] == expected


def test_a_finished_game_has_no_move_to_ask_for(address):
    moves = ["f2f3", "e7e5", "g2g4", "d8h4"]
    assert call(address + "/api/move", {"player": "jev", "moves": moves})[0] == 400


def test_a_model_failure_is_a_plain_502(address, monkeypatch):
    def broken(*_):
        raise server.SlmError("secret path /home/x")
    monkeypatch.setattr(server.PLAYERS, "move", broken)
    status, body = call(address + "/api/move", {"player": "qwen", "moves": []})
    assert status == 502 and b"secret" not in body


def test_a_used_up_quota_says_when_jev_is_back(address, monkeypatch):
    def used_up(*_):
        raise server.JevLimit(600)
    monkeypatch.setattr(server.PLAYERS, "move", used_up)
    status, body = call(address + "/api/move", {"player": "jev", "moves": []})
    assert status == 503 and b"back at" in body


@pytest.mark.parametrize("value", [[], {}, 5, None])
def test_a_choice_that_is_not_text_is_refused(value):
    with pytest.raises(server.BadRequest):
        server.pick({"style": value}, "style", {"described"})
