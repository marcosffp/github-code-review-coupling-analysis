from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from itertools import pairwise

import pytest

from revarq.adapters.github.graphql.search_intervals import search_intervals
from revarq.domain.errors import ContractViolation, PermanentError
from revarq.ports.parallel_map import ParallelMap

_START = datetime(2025, 1, 1, tzinfo=UTC)
_END = _START + timedelta(days=64)


def _uniform(per_day: float) -> Callable[[datetime, datetime], int]:
    """Contagem proporcional ao tamanho do intervalo (PRs uniformes no tempo)."""

    def count(start: datetime, end: datetime) -> int:
        return int((end - start).total_seconds() / 86400 * per_day)

    return count


def test_below_the_cap_is_a_single_interval() -> None:
    assert search_intervals(lambda _s, _e: 1000, _START, _END) == ((_START, _END),)


def test_above_the_cap_is_split_until_it_fits() -> None:
    intervals = search_intervals(_uniform(100), _START, _END)

    assert len(intervals) == 8
    assert all(_uniform(100)(start, end) <= 1000 for start, end in intervals)


def test_intervals_are_ordered_contiguous_and_cover_everything() -> None:
    intervals = search_intervals(_uniform(37), _START, _END)

    assert intervals[0][0] == _START
    assert intervals[-1][1] == _END
    for (_, previous_end), (next_start, _) in pairwise(intervals):
        assert previous_end == next_start
    assert all(start < end for start, end in intervals)


def test_uneven_density_only_splits_the_dense_part() -> None:
    boundary = _START + timedelta(days=1)

    def count(start: datetime, end: datetime) -> int:
        dense = start < boundary and end - start > timedelta(hours=1)
        return 5000 if dense else 10

    intervals = search_intervals(count, _START, _START + timedelta(days=4), cap=1000)

    assert intervals[0][0] == _START
    assert intervals[-1][1] == _START + timedelta(days=4)
    assert len(intervals) > 2


def test_one_second_interval_above_the_cap_is_a_permanent_error() -> None:
    with pytest.raises(PermanentError, match="cannot be split"):
        search_intervals(lambda _s, _e: 5000, _START, _START + timedelta(seconds=1))


def test_the_dense_second_is_found_by_splitting() -> None:
    hot = _START + timedelta(seconds=5)

    def count(start: datetime, end: datetime) -> int:
        return 2000 if start <= hot <= end else 0

    with pytest.raises(PermanentError):
        search_intervals(count, _START, _START + timedelta(seconds=64))


def test_zero_width_interval_above_the_cap_is_a_permanent_error() -> None:
    with pytest.raises(PermanentError):
        search_intervals(lambda _s, _e: 5000, _START, _START)


def test_splitting_always_terminates_on_odd_widths() -> None:
    calls: list[int] = []

    def count(start: datetime, end: datetime) -> int:
        calls.append(1)
        return 1 if end - start <= timedelta(seconds=3) else 2000

    intervals = search_intervals(count, _START, _START + timedelta(seconds=13))

    assert intervals[0][0] == _START
    assert intervals[-1][1] == _START + timedelta(seconds=13)
    assert len(calls) < 100


def test_custom_cap() -> None:
    intervals = search_intervals(_uniform(10), _START, _START + timedelta(days=4), cap=20)

    assert len(intervals) == 2


def test_start_after_end_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation):
        search_intervals(lambda _s, _e: 0, _END, _START)


def test_naive_dates_are_rejected() -> None:
    with pytest.raises(ContractViolation):
        search_intervals(lambda _s, _e: 0, datetime(2025, 1, 1), _END)  # noqa: DTZ001


def test_cap_must_be_positive() -> None:
    with pytest.raises(ContractViolation):
        search_intervals(lambda _s, _e: 0, _START, _END, cap=0)


def test_the_parallel_split_makes_the_same_requests_and_gives_the_same_bands() -> None:
    uniform = _uniform(40)
    serial_calls: list[tuple[datetime, datetime]] = []
    parallel_calls: list[tuple[datetime, datetime]] = []

    def recording(
        calls: list[tuple[datetime, datetime]],
    ) -> Callable[[datetime, datetime], int]:
        def count(low: datetime, high: datetime) -> int:
            calls.append((low, high))
            return uniform(low, high)

        return count

    class PoolMap:
        def __call__[T, R](self, function: Callable[[T], R], items: Sequence[T]) -> list[R]:
            with ThreadPoolExecutor(4) as pool:
                return list(pool.map(function, items))

    parallel_map: ParallelMap = PoolMap()
    serial = search_intervals(recording(serial_calls), _START, _END, 1000)
    parallel = search_intervals(
        recording(parallel_calls), _START, _END, 1000, parallel=parallel_map
    )

    assert parallel == serial
    assert len(parallel) > 2
    assert sorted(parallel_calls) == sorted(serial_calls)  # cada faixa é contada uma só vez
