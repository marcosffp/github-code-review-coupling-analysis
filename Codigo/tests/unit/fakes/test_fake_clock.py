from datetime import UTC, datetime, timedelta

from revarq.ports.clock import Clock, Sleeper
from tests.fakes.fake_clock import FakeClock, FakeSleeper


def test_clock_starts_at_given_instant_and_advances() -> None:
    start = datetime(2026, 3, 1, tzinfo=UTC)
    clock = FakeClock(start)
    port: Clock = clock

    clock.advance(60)

    assert port.now() == start + timedelta(seconds=60)


def test_sleeper_records_and_advances_clock() -> None:
    clock = FakeClock()
    sleeper = FakeSleeper(clock)
    port: Sleeper = sleeper
    before = clock.now()

    port.sleep(30)

    assert clock.now() - before == timedelta(seconds=30)
    assert sleeper.sleeps == [30]
