import threading

from arena import jev_client
from arena.pace import Pace


def busiest_minute(starts):
    return max(sum(first <= other < first + 60 for other in starts) for first in starts)


def test_ten_a_minute_is_never_exceeded_even_with_several_callers():
    slept, lock = [], threading.Lock()

    def sleep(seconds):
        with lock:
            slept.append(seconds)

    pace = Pace(clock=lambda: 0.0, sleep=sleep)
    callers = [threading.Thread(target=lambda: [pace.wait(10) for _ in range(10)]) for _ in range(4)]
    for caller in callers:
        caller.start()
    for caller in callers:
        caller.join()
    starts = sorted([0.0, *slept])  # the clock stands still, so each sleep is that call's start time
    assert len(starts) == 40 and busiest_minute(starts) == 10


def test_no_limit_means_no_waiting():
    slept = []
    pace = Pace(clock=lambda: 0.0, sleep=slept.append)
    for _ in range(5):
        pace.wait(0)
    assert slept == []


def test_every_attempt_keeps_to_the_pace(monkeypatch):
    seen = []

    class Slow:
        def wait(self, per_minute):
            seen.append(per_minute)

    monkeypatch.setattr(jev_client, "_pace", Slow())
    monkeypatch.setenv("JEV_PER_MINUTE", "10")
    monkeypatch.setenv("JEV_URL", "http://127.0.0.1:9/")
    monkeypatch.setattr(jev_client, "BACKOFF_S", 0)
    try:
        jev_client.ask("x", {})
    except jev_client.JevError:
        pass
    assert seen == [10] * jev_client.MAX_ATTEMPTS  # retries count towards the limit too
