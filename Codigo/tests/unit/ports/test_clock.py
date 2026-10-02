from datetime import UTC, datetime

from revarq.ports.clock import Clock, Sleeper


class _FixedClock:
    def now(self) -> datetime:
        return datetime(2026, 1, 1, tzinfo=UTC)


class _RecordingSleeper:
    def __init__(self) -> None:
        self.calls: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.calls.append(seconds)


def test_structural_implementations_satisfy_ports() -> None:
    clock: Clock = _FixedClock()
    sleeper: Sleeper = _RecordingSleeper()

    sleeper.sleep(1.5)

    assert clock.now().year == 2026
