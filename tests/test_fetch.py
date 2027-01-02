import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import fetch  # noqa


class Refused:
    status_code = 403


@pytest.fixture
def refused(monkeypatch):
    """Every request answers 403 after 9 seconds on a fake clock."""
    state = dict(calls=0, clock=0.0)

    def request(*a, **kw):
        state["calls"] += 1
        state["clock"] += 9
        return Refused()

    monkeypatch.delenv("FRED_API_KEY", raising=False)
    monkeypatch.setattr(fetch, "_fred_spent", 0.0)
    monkeypatch.setattr(fetch.requests, "request", request)
    monkeypatch.setattr(fetch.time, "monotonic", lambda: state["clock"])
    monkeypatch.setattr(fetch.time, "sleep", lambda s: state.update(clock=state["clock"] + s))
    return state


def test_refused_fred_series_fails_after_two_tries(refused):
    with pytest.raises(RuntimeError, match="HTTP 403"):
        fetch.fetch_fred("X")
    assert refused["calls"] == 2
    assert refused["clock"] == 9 + 1 + 9   # no wait after the last try


def test_fred_stops_when_time_budget_is_used(refused):
    for _ in range(200):
        with pytest.raises(RuntimeError):
            fetch.fetch_fred("X")
    assert fetch.FRED_BUDGET_S <= refused["clock"] < fetch.FRED_BUDGET_S + 60
    calls = refused["calls"]
    with pytest.raises(RuntimeError, match="time budget"):
        fetch.fetch_fred("X")
    assert refused["calls"] == calls
