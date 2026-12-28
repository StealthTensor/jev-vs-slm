import json
import signal
import subprocess
import sys
import time

import pytest

from arena.running import STOPPED, in_parallel
from arena.store import append_row, read_rows, write_json


def test_a_line_cut_short_by_a_kill_is_dropped_and_the_file_still_grows(tmp_path):
    path = tmp_path / "rows.jsonl"
    append_row(path, {"a": 1})
    with path.open("a") as out:
        out.write('{"a": 2, "b"')
    assert read_rows(path) == [{"a": 1}]
    append_row(path, {"a": 3})
    assert read_rows(path) == [{"a": 1}, {"a": 3}]
    assert read_rows(tmp_path / "missing.jsonl") == []


def test_json_is_replaced_in_one_step(tmp_path):
    path = tmp_path / "games/one.json"
    write_json(path, {"a": 1})
    write_json(path, {"a": 2})
    assert json.loads(path.read_text()) == {"a": 2} and list(path.parent.iterdir()) == [path]


def test_a_failure_cancels_the_waiting_jobs():
    done = []

    def job(number):
        if number == 0:
            raise RuntimeError("stop")
        time.sleep(0.02)
        done.append(number)

    with pytest.raises(RuntimeError):
        list(in_parallel(job, range(200), 2))
    assert len(done) < 10


def test_kill_runs_the_cleanup_and_does_not_finish_the_queue():
    program = (
        "import time\nfrom arena.running import exit_cleanly_on_kill, in_parallel\nexit_cleanly_on_kill()\n"
        "try:\n    print('ready', flush=True)\n    list(in_parallel(lambda _: time.sleep(0.2), range(500), 1))\n"
        "finally:\n    print('cleaned', flush=True)\n"
    )
    process = subprocess.Popen([sys.executable, "-c", program], stdout=subprocess.PIPE, text=True)
    assert process.stdout.readline() == "ready\n"
    time.sleep(0.3)
    process.send_signal(signal.SIGTERM)
    out, _ = process.communicate(timeout=5)
    assert out == "cleaned\n" and process.returncode == STOPPED
