from datetime import UTC, date, datetime, timedelta, timezone
from itertools import pairwise

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid

_END = date(2024, 12, 31)
_LIMIT = datetime(2025, 1, 1, tzinfo=UTC)


def _grid(days: int = 30, count: int = 24) -> FixedWindowGrid:
    return FixedWindowGrid(_END, days, count)


def test_defaults_are_24_windows_of_30_days() -> None:
    grid = FixedWindowGrid(_END)
    assert grid.days == 30
    assert grid.count == 24
    assert grid.end == _END


def test_last_window_ends_at_midnight_after_the_end_date() -> None:
    start, end = _grid().bounds(24)
    assert end == _LIMIT
    assert start == _LIMIT - timedelta(days=30)


def test_first_window_starts_count_windows_before_the_limit() -> None:
    start, end = _grid().bounds(1)
    assert start == _LIMIT - timedelta(days=720)
    assert end == _LIMIT - timedelta(days=690)
    assert _grid().span() == (start, _LIMIT)


def test_windows_are_one_to_count() -> None:
    assert _grid(count=3).windows() == (1, 2, 3)


def test_windows_are_contiguous_without_gap_or_overlap() -> None:
    grid = _grid()
    bounds = [grid.bounds(k) for k in grid.windows()]
    assert len(bounds) == 24
    for (_, previous_end), (next_start, _) in pairwise(bounds):
        assert previous_end == next_start
    assert all(end - start == timedelta(days=30) for start, end in bounds)


def test_instant_at_the_end_belongs_to_the_window_that_ends_there() -> None:
    grid = _grid()
    for k in grid.windows():
        assert grid.window_of(grid.bounds(k)[1]) == k


def test_instant_at_the_start_belongs_to_the_previous_window() -> None:
    grid = _grid()
    for k in range(2, 25):
        assert grid.window_of(grid.bounds(k)[0]) == k - 1


def test_first_and_last_instants_of_the_grid() -> None:
    grid = _grid()
    start, end = grid.span()
    assert grid.window_of(start) is None
    assert grid.window_of(start + timedelta(microseconds=1)) == 1
    assert grid.window_of(end) == 24
    assert grid.window_of(end + timedelta(microseconds=1)) is None


def test_instant_outside_the_grid_is_none() -> None:
    assert _grid().window_of(datetime(2020, 1, 1, tzinfo=UTC)) is None
    assert _grid().window_of(datetime(2030, 1, 1, tzinfo=UTC)) is None


def test_snapshot_moment_is_the_end_of_the_window() -> None:
    grid = _grid()
    assert grid.snapshot_moment(5) == grid.bounds(5)[1]


def test_offset_instant_is_compared_in_utc() -> None:
    zone = timezone(timedelta(hours=-3))
    moment = datetime(2024, 12, 31, 21, 0, tzinfo=zone)  # 2025-01-01T00:00Z, exactly the limit
    assert _grid().window_of(moment) == 24


def test_daylight_saving_does_not_move_the_boundaries() -> None:
    # 2024-03-10 is the US spring-forward day; the grid is plain UTC arithmetic
    grid = FixedWindowGrid(date(2024, 3, 10), 30, 2)
    start, end = grid.bounds(2)
    assert end == datetime(2024, 3, 11, tzinfo=UTC)
    assert end - start == timedelta(days=30)
    assert all(bound.utcoffset() == timedelta(0) for bound in grid.span())


def test_naive_instant_is_rejected() -> None:
    with pytest.raises(ContractViolation, match="timezone-aware"):
        _grid().window_of(datetime(2024, 6, 1))  # noqa: DTZ001


@pytest.mark.parametrize("k", [0, 25, -1])
def test_unknown_window_is_rejected(k: int) -> None:
    with pytest.raises(ContractViolation, match="unknown window"):
        _grid().bounds(k)
    with pytest.raises(ContractViolation, match="unknown window"):
        _grid().snapshot_moment(k)


@pytest.mark.parametrize(("days", "count"), [(0, 24), (-1, 24), (30, 0), (30, -2)])
def test_non_positive_size_is_rejected(days: int, count: int) -> None:
    with pytest.raises(ContractViolation):
        FixedWindowGrid(_END, days, count)


def test_datetime_as_end_date_is_rejected() -> None:
    with pytest.raises(ContractViolation, match="date"):
        FixedWindowGrid(datetime(2024, 12, 31, tzinfo=UTC), 30, 24)
