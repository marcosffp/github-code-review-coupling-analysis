import threading

import pytest

from revarq.adapters.github.http.token_pool import PoolLanes, TokenPool
from revarq.application.lane_map import LaneMap
from revarq.application.lane_scheduler import LaneScheduler
from revarq.domain.errors import PermanentError
from tests.fakes.fake_clock import FakeClock, FakeSleeper
from tests.fakes.fake_run_logger import FakeRunLogger


def _scheduler(tokens: list[str]) -> tuple[LaneScheduler, TokenPool]:
    clock = FakeClock()
    pool = TokenPool(tokens, None)
    scheduler = LaneScheduler(PoolLanes(pool), clock, FakeSleeper(clock), FakeRunLogger())
    return scheduler, pool


def test_the_results_follow_the_order_of_the_items_not_of_the_lanes() -> None:
    scheduler, _ = _scheduler(["a", "b", "c"])
    lane_map = LaneMap(lambda: scheduler)

    results = lane_map(lambda n: n * n, list(range(40)))

    assert results == [n * n for n in range(40)]


def test_each_item_runs_once_on_a_thread_bound_to_a_lane() -> None:
    scheduler, pool = _scheduler(["a", "b", "c", "d"])
    lane_map = LaneMap(lambda: scheduler)
    bound: list[str | None] = []
    lock = threading.Lock()

    def work(n: int) -> int:
        with lock:
            bound.append(pool.bound_token())
        return n

    lane_map(work, list(range(24)))

    assert len(bound) == 24
    assert None not in bound
    assert set(bound) <= {"a", "b", "c", "d"}


def test_without_a_scheduler_or_with_one_item_it_runs_in_the_calling_thread() -> None:
    caller = threading.get_ident()
    seen: list[int] = []

    def work(n: int) -> int:
        seen.append(threading.get_ident())
        return n + 1

    assert LaneMap(lambda: None)(work, [1, 2, 3]) == [2, 3, 4]
    scheduler, _ = _scheduler(["a", "b"])
    assert LaneMap(lambda: scheduler)(work, [9]) == [10]
    assert set(seen) == {caller}


def test_an_error_in_one_item_reaches_the_caller() -> None:
    scheduler, _ = _scheduler(["a", "b"])

    def work(n: int) -> int:
        if n == 3:
            raise PermanentError("boom")
        return n

    with pytest.raises(PermanentError, match="boom"):
        LaneMap(lambda: scheduler)(work, list(range(8)))
