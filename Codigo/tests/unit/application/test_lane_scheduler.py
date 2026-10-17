import threading
from datetime import timedelta

import pytest

from revarq.adapters.github.http.token_pool import PoolLanes, TokenPool
from revarq.application.lane_scheduler import LaneScheduler
from revarq.domain.errors import ConfigurationError, TokenUnavailable
from tests.fakes.fake_clock import FakeClock, FakeSleeper
from tests.fakes.fake_run_logger import FakeRunLogger


def _scheduler(
    tokens: list[str], accounts: dict[str, str] | None = None, **kwargs: int
) -> tuple[LaneScheduler, TokenPool, FakeClock, FakeSleeper, FakeRunLogger]:
    clock = FakeClock()
    sleeper = FakeSleeper(clock)
    logger = FakeRunLogger()
    pool = TokenPool(tokens, accounts)
    return (
        LaneScheduler(PoolLanes(pool), clock, sleeper, logger, **kwargs),
        pool,
        clock,
        sleeper,
        logger,
    )


def test_every_unit_runs_exactly_once_across_the_lanes() -> None:
    scheduler, pool, *_ = _scheduler(["a", "b", "c"])
    seen: list[str] = []
    lock = threading.Lock()

    def execute(unit: str) -> bool:
        assert pool.is_bound()
        with lock:
            seen.append(unit)
        return True

    results = scheduler.run([f"u{i}" for i in range(30)], execute)

    assert sorted(seen) == sorted(f"u{i}" for i in range(30))
    assert all(results.values())
    assert len(results) == 30


def test_each_thread_uses_only_the_token_of_its_lane() -> None:
    scheduler, pool, *_ = _scheduler(["a", "b"])
    used: dict[str, set[str | None]] = {}
    lock = threading.Lock()

    def execute(unit: str) -> bool:
        with lock:
            used.setdefault(
                threading.current_thread().name + str(id(threading.current_thread())), set()
            ).add(pool.bound_token())
        return True

    scheduler.run([f"u{i}" for i in range(20)], execute)

    assert all(len(tokens) == 1 for tokens in used.values())


def test_a_unit_handed_back_by_a_cooling_token_is_taken_by_another_lane() -> None:
    scheduler, pool, clock, _, logger = _scheduler(["a", "b"])
    ran_on: dict[str, str | None] = {}
    first = {"done": False}
    gate = threading.Lock()

    def execute(unit: str) -> bool:
        token = pool.bound_token()
        with gate:
            if unit == "u0" and not first["done"]:
                first["done"] = True
                assert token is not None
                pool.cool(
                    token, clock.now() + timedelta(minutes=30), "graphql points limit exhausted"
                )
                raise TokenUnavailable("x", "exhausted", clock.now() + timedelta(minutes=30))
        ran_on[unit] = token
        return True

    results = scheduler.run(["u0", "u1", "u2", "u3"], execute)

    assert results == {"u0": True, "u1": True, "u2": True, "u3": True}
    assert any("handed back" in line for line in logger.infos)


def test_a_cooling_lane_sleeps_instead_of_polling_and_resumes() -> None:
    scheduler, _, clock, sleeper, _ = _scheduler(["a"])
    calls = {"n": 0}

    def execute(unit: str) -> bool:
        calls["n"] += 1
        if calls["n"] == 1:
            raise TokenUnavailable("t", "limit", clock.now() + timedelta(seconds=100))
        return True

    results = scheduler.run(["u"], execute)

    assert results == {"u": True}
    assert (
        calls["n"] == 2
    )  # uma tentativa recusada, uma depois da espera: nada de ciclo de tentativas
    assert sum(sleeper.sleeps) >= 100
    assert max(sleeper.sleeps) <= 30.0  # dormida em fatias


def test_without_a_reset_time_the_lane_waits_a_minute() -> None:
    scheduler, _, _, sleeper, _ = _scheduler(["a"])
    calls = {"n": 0}

    def execute(unit: str) -> bool:
        calls["n"] += 1
        if calls["n"] == 1:
            raise TokenUnavailable("t", "unknown reset")
        return True

    scheduler.run(["u"], execute)

    assert sum(sleeper.sleeps) >= 60


def test_a_rejected_token_retires_its_lane_and_a_standby_lane_takes_over() -> None:
    scheduler, pool, _, _, logger = _scheduler(["a", "b"], max_lanes=1)
    state = {"first": True}

    def execute(unit: str) -> bool:
        token = pool.bound_token()
        if state["first"]:
            state["first"] = False
            assert token == "a"
            pool.disable("a", "credentials rejected (401)")
            raise TokenUnavailable("a", "credentials rejected (401)", permanent=True)
        assert token == "b"
        return True

    results = scheduler.run(["u1", "u2"], execute)

    assert results == {"u1": True, "u2": True}
    assert any("takes over" in line for line in logger.infos)


def test_when_every_token_is_rejected_the_run_stops_with_a_clear_error() -> None:
    scheduler, pool, *_ = _scheduler(["a", "b"])

    def execute(unit: str) -> bool:
        for token in ("a", "b"):
            pool.disable(token, "credentials rejected (401)")
        raise TokenUnavailable("a", "credentials rejected (401)", permanent=True)

    with pytest.raises(ConfigurationError, match="no usable GitHub token"):
        scheduler.run(["u1", "u2"], execute)


def test_an_unexpected_error_stops_the_other_workers_and_is_raised() -> None:
    scheduler, *_ = _scheduler(["a", "b"])

    def execute(unit: str) -> bool:
        if unit == "u3":
            raise RuntimeError("boom")
        return True

    with pytest.raises(RuntimeError, match="boom"):
        scheduler.run([f"u{i}" for i in range(10)], execute)


def test_tokens_of_the_same_account_are_one_lane() -> None:
    scheduler, pool, *_ = _scheduler(["a1", "a2", "b1"], {"a1": "A", "a2": "A", "b1": "B"})

    assert len(PoolLanes(pool).lanes()) == 2
    assert scheduler.run(["u1", "u2", "u3"], lambda unit: True) == {
        "u1": True,
        "u2": True,
        "u3": True,
    }


def test_a_second_token_of_the_account_replaces_a_rejected_one_inside_the_lane() -> None:
    scheduler, pool, *_ = _scheduler(["a1", "a2"], {"a1": "A", "a2": "A"})
    pool.disable("a1", "credentials rejected (401)")

    def execute(unit: str) -> bool:
        assert pool.bound_token() == "a2"
        return True

    assert scheduler.run(["u"], execute) == {"u": True}


def test_logs_name_the_worker_without_revealing_the_token() -> None:
    scheduler, _, _, _, logger = _scheduler(["ghp_secretvalue123"])

    scheduler.run(["u"], lambda unit: True)

    text = "\n".join(logger.infos)
    assert "tk-" in text
    assert "ghp_secretvalue123" not in text


def test_a_failed_unit_is_reported_as_failed_not_retried() -> None:
    scheduler, *_ = _scheduler(["a"])
    calls: list[str] = []

    def execute(unit: str) -> bool:
        calls.append(unit)
        return False

    assert scheduler.run(["u"], execute) == {"u": False}
    assert calls == ["u"]


def test_a_unit_that_always_trips_the_limit_is_given_up_while_the_others_finish() -> None:
    scheduler, _, clock, _, logger = _scheduler(["a", "b"])
    attempts = {"poison": 0}

    def execute(unit: str) -> bool:
        if unit == "poison":
            attempts["poison"] += 1
            raise TokenUnavailable(
                "t",
                "secondary rate limit",
                clock.now() + timedelta(seconds=5),
                after_request=True,
            )
        return True

    results = scheduler.run(["poison", *[f"u{i}" for i in range(6)]], execute)

    assert results["poison"] is False
    assert all(results[f"u{i}"] for i in range(6))
    assert attempts["poison"] <= 12  # MAX_HANDBACKS + folga: não insiste para sempre
    assert any("given up" in reason for _, reason in logger.failures)


def test_a_quota_wide_outage_never_counts_as_a_poison_unit() -> None:
    scheduler, _, clock, _, _ = _scheduler(["a"])
    calls = {"n": 0}

    def execute(unit: str) -> bool:
        calls["n"] += 1
        if calls["n"] <= 30:  # 30 recusas seguidas, nenhuma outra unidade terminou
            raise TokenUnavailable("t", "limit", clock.now() + timedelta(seconds=5))
        return True

    assert scheduler.run(["u"], execute) == {"u": True}


def test_a_lane_parked_for_the_hour_hands_the_work_to_a_standby_lane() -> None:
    scheduler, pool, clock, _, logger = _scheduler(["a", "b"], max_lanes=1)
    state = {"first": True}
    ran_on: dict[str, str | None] = {}

    def execute(unit: str) -> bool:
        token = pool.bound_token()
        if state["first"]:
            state["first"] = False
            assert token is not None
            pool.cool(token, clock.now() + timedelta(hours=1), "graphql points limit exhausted")
            raise TokenUnavailable("a", "exhausted", clock.now() + timedelta(hours=1))
        ran_on[unit] = token
        return True

    results = scheduler.run(["u1", "u2"], execute)

    assert results == {"u1": True, "u2": True}
    assert "b" in ran_on.values()
    assert any("takes over a parked lane" in line for line in logger.infos)
