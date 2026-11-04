from datetime import UTC, datetime

from revarq.domain.rules.staleness import is_stale

_END = datetime(2026, 10, 24, tzinfo=UTC)


def test_seen_before_the_end_of_the_period_it_expires_once_the_end_has_passed() -> None:
    seen = datetime(2026, 10, 17, 12, tzinfo=UTC)

    assert is_stale(_END, seen, now=datetime(2026, 10, 24, 0, 0, 1, tzinfo=UTC))
    assert is_stale(_END, seen, now=_END)


def test_before_the_end_of_the_period_it_is_still_the_best_answer() -> None:
    seen = datetime(2026, 10, 17, 12, tzinfo=UTC)

    assert not is_stale(_END, seen, now=datetime(2026, 10, 23, 23, tzinfo=UTC))


def test_seen_after_the_end_of_the_period_it_never_expires() -> None:
    seen = datetime(2026, 10, 24, 0, 0, 1, tzinfo=UTC)

    assert not is_stale(_END, seen, now=datetime(2027, 1, 1, tzinfo=UTC))


def test_without_a_period_it_never_expires() -> None:
    assert not is_stale(
        None, datetime(2020, 1, 1, tzinfo=UTC), now=datetime(2030, 1, 1, tzinfo=UTC)
    )
