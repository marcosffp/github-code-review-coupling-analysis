import threading

import pytest

from revarq.application.parallel_groups import run_groups
from revarq.domain.errors import ContractViolation

_TIMEOUT = 5.0


def test_serial_run_returns_the_results_in_input_order() -> None:
    assert run_groups([1, 2, 3], lambda group: group * 10, 1) == [10, 20, 30]


def test_empty_input_runs_nothing() -> None:
    assert run_groups([], lambda group: group, 4) == []


def test_parallel_run_returns_results_in_input_order_whatever_finishes_first() -> None:
    second_done = threading.Event()

    def body(group: int) -> int:
        if group == 0:
            assert second_done.wait(_TIMEOUT)  # o primeiro só termina depois do segundo
        else:
            second_done.set()
        return group

    assert run_groups([0, 1], body, 2) == [0, 1]


def test_groups_run_at_the_same_time() -> None:
    barrier = threading.Barrier(3, timeout=_TIMEOUT)

    def body(group: int) -> int:
        barrier.wait()
        return group

    assert run_groups([0, 1, 2], body, 3) == [0, 1, 2]


def test_never_uses_more_workers_than_requested() -> None:
    lock = threading.Lock()
    state = {"running": 0, "peak": 0}

    def body(group: int) -> int:
        with lock:
            state["running"] += 1
            state["peak"] = max(state["peak"], state["running"])
        with lock:
            state["running"] -= 1
        return group

    run_groups(list(range(20)), body, 2)

    assert state["peak"] <= 2


def test_the_first_error_in_input_order_is_raised_after_the_others_stop() -> None:
    later_raised = threading.Event()

    def body(group: int) -> int:
        if group == 1:
            later_raised.set()
            raise ContractViolation("second")
        assert later_raised.wait(_TIMEOUT)  # o primeiro só falha depois do segundo
        raise ContractViolation("first")

    with pytest.raises(ContractViolation, match="first"):
        run_groups([0, 1], body, 2)


def test_serial_error_stops_at_once() -> None:
    seen: list[int] = []

    def body(group: int) -> int:
        seen.append(group)
        raise ContractViolation("boom")

    with pytest.raises(ContractViolation, match="boom"):
        run_groups([0, 1, 2], body, 1)

    assert seen == [0]


def test_a_non_positive_worker_count_is_rejected() -> None:
    with pytest.raises(ContractViolation, match="max_workers"):
        run_groups([1], lambda group: group, 0)
