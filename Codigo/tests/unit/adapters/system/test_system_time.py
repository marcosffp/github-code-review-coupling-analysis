import time
from datetime import UTC

import pytest

from revarq.adapters.system.system_clock import SystemClock
from revarq.adapters.system.system_sleeper import SystemSleeper


def test_clock_returns_utc_now() -> None:
    assert SystemClock().now().tzinfo is UTC


def test_sleeper_delegates_to_time_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[float] = []
    monkeypatch.setattr(time, "sleep", calls.append)

    SystemSleeper().sleep(2.5)

    assert calls == [2.5]


def test_sleeper_ignores_non_positive_durations(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[float] = []
    monkeypatch.setattr(time, "sleep", calls.append)

    SystemSleeper().sleep(-1)

    assert calls == []
