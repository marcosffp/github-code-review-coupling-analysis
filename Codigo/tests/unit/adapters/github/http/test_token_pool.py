import threading
from datetime import UTC, datetime, timedelta

import pytest

from revarq.adapters.github.http.token_pool import TokenPool
from revarq.domain.errors import ConfigurationError, ContractViolation
from tests.fakes.threads import run_in_threads

_THREADS = 8
_ROUNDS = 200

_NOW = datetime(2026, 1, 1, tzinfo=UTC)
_LATER = _NOW + timedelta(minutes=10)
_CORE = "core"


def test_picks_first_token_with_unknown_budget() -> None:
    pool = TokenPool(["a", "b"])

    assert pool.usable(10, _NOW, _CORE) == "a"


def test_skips_token_below_floor() -> None:
    pool = TokenPool(["a", "b"])
    pool.record("a", _CORE, remaining=5, reset_at=_LATER)

    assert pool.usable(10, _NOW, _CORE) == "b"


def test_token_exactly_at_floor_is_not_usable() -> None:
    pool = TokenPool(["a"])
    pool.record("a", _CORE, remaining=10, reset_at=_LATER)

    assert pool.usable(10, _NOW, _CORE) is None


def test_token_above_floor_is_usable() -> None:
    pool = TokenPool(["a"])
    pool.record("a", _CORE, remaining=11, reset_at=_LATER)

    assert pool.usable(10, _NOW, _CORE) == "a"


def test_returns_to_token_whose_reset_has_passed() -> None:
    pool = TokenPool(["a", "b"])
    pool.record("a", _CORE, remaining=0, reset_at=_LATER)
    pool.record("b", _CORE, remaining=0, reset_at=_LATER + timedelta(hours=1))

    assert pool.usable(0, _LATER, _CORE) == "a"


def test_none_when_all_tokens_are_exhausted() -> None:
    pool = TokenPool(["a", "b"])
    pool.record("a", _CORE, remaining=0, reset_at=_LATER)
    pool.record("b", _CORE, remaining=0, reset_at=_LATER)

    assert pool.usable(0, _NOW, _CORE) is None


def test_budgets_are_kept_per_resource() -> None:
    pool = TokenPool(["a"])
    pool.record("a", "search", remaining=0, reset_at=_LATER)

    assert pool.usable(0, _NOW, "search") is None
    assert pool.usable(0, _NOW, "graphql") == "a"


def test_floor_is_capped_at_a_tenth_of_the_bucket_limit() -> None:
    pool = TokenPool(["a"])
    pool.record("a", "search", remaining=29, reset_at=_LATER, limit=30)

    # floor 50 would block everything; for a 30-request bucket it is capped at 3
    assert pool.usable(50, _NOW, "search") == "a"
    pool.record("a", "search", remaining=3, reset_at=_LATER, limit=30)
    assert pool.usable(50, _NOW, "search") is None


def test_floor_without_limit_is_used_as_given() -> None:
    pool = TokenPool(["a"])
    pool.record("a", _CORE, remaining=29, reset_at=_LATER)

    assert pool.usable(50, _NOW, _CORE) is None


def test_earliest_reset_is_minimum_of_recorded_tokens_for_the_resource() -> None:
    pool = TokenPool(["a", "b", "c"])
    pool.record("a", _CORE, remaining=0, reset_at=_LATER + timedelta(minutes=5))
    pool.record("b", _CORE, remaining=0, reset_at=_LATER)
    pool.record("c", "search", remaining=0, reset_at=_NOW)

    assert pool.earliest_reset(_CORE) == _LATER


def test_earliest_reset_is_none_without_records_for_the_resource() -> None:
    pool = TokenPool(["a"])
    pool.record("a", "search", remaining=0, reset_at=_LATER)

    assert pool.earliest_reset(_CORE) is None


def test_len_is_number_of_tokens() -> None:
    assert len(TokenPool(["a", "b", "c"])) == 3


def test_repr_does_not_leak_tokens() -> None:
    pool = TokenPool(["secret-one", "secret-two"])
    pool.record("secret-one", _CORE, remaining=0, reset_at=_LATER)

    assert "secret" not in repr(pool)
    assert "secret" not in str(pool)


@pytest.mark.parametrize("tokens", [[], ["a", " "], ["a", ""], ["a", "a"]])
def test_invalid_token_lists_are_rejected(tokens: list[str]) -> None:
    with pytest.raises(ConfigurationError):
        TokenPool(tokens)


def test_configuration_errors_do_not_leak_tokens() -> None:
    with pytest.raises(ConfigurationError) as info:
        TokenPool(["secret-dup", "secret-dup"])

    assert "secret" not in str(info.value)


def test_record_for_unknown_token_is_contract_violation_without_leak() -> None:
    pool = TokenPool(["a"])

    with pytest.raises(ContractViolation) as info:
        pool.record("secret-unknown", _CORE, remaining=1, reset_at=_LATER)

    assert "secret" not in str(info.value)


def test_negative_floor_is_contract_violation() -> None:
    with pytest.raises(ContractViolation):
        TokenPool(["a"]).usable(-1, _NOW, _CORE)


def test_concurrent_records_for_new_resources_never_break_readers() -> None:
    pool = TokenPool(["a", "b"])

    def _hammer(index: int) -> None:
        for round_number in range(_ROUNDS):
            resource = f"r{index}-{round_number}"
            pool.record("a", resource, remaining=1, reset_at=_LATER)
            pool.earliest_reset(f"r{(index + 1) % _THREADS}-{round_number}")
            pool.usable(0, _NOW, resource)

    run_in_threads(_THREADS, _hammer)

    for index in range(_THREADS):
        assert pool.earliest_reset(f"r{index}-{_ROUNDS - 1}") == _LATER


def test_concurrent_records_lose_no_update() -> None:
    pool = TokenPool(["a", "b"])

    def _record(index: int) -> None:
        for round_number in range(_ROUNDS):
            pool.record("a", f"r{index}", remaining=round_number, reset_at=_LATER)

    run_in_threads(_THREADS, _record)

    # a última atualização de cada thread vale: remaining = _ROUNDS - 1
    for index in range(_THREADS):
        assert pool.usable(_ROUNDS - 2, _NOW, f"r{index}") == "a"
        assert pool.usable(_ROUNDS - 1, _NOW, f"r{index}") == "b"


def test_usable_never_returns_a_token_below_the_floor_under_concurrency() -> None:
    pool = TokenPool(["a", "b"])
    pool.record("a", _CORE, remaining=0, reset_at=_LATER)
    pool.record("b", _CORE, remaining=100, reset_at=_LATER)
    picked: list[str | None] = []

    def _pick(index: int) -> None:
        for _ in range(_ROUNDS):
            picked.append(pool.usable(10, _NOW, _CORE))

    run_in_threads(_THREADS, _pick)

    assert len(picked) == _THREADS * _ROUNDS
    assert set(picked) == {"b"}


def test_tokens_of_the_same_account_share_one_budget() -> None:
    pool = TokenPool(["a1", "a2", "b1"], {"a1": "A", "a2": "A", "b1": "B"})
    now = datetime(2026, 10, 24, tzinfo=UTC)
    pool.record("a1", "graphql", 0, now + timedelta(hours=1), 5000)

    assert pool.usable(100, now, "graphql") == "b1"  # a2 divide o orçamento esgotado de a1


def test_without_an_account_map_every_token_has_its_own_budget() -> None:
    pool = TokenPool(["a1", "a2"])
    now = datetime(2026, 10, 24, tzinfo=UTC)
    pool.record("a1", "graphql", 0, now + timedelta(hours=1), 5000)

    assert pool.usable(100, now, "graphql") == "a2"


def test_one_request_in_flight_per_account() -> None:
    pool = TokenPool(["a1", "a2"], {"a1": "A", "a2": "A"})

    with pool.gate("a1"):
        assert pool.gate("a2") is pool.gate("a1")  # a mesma trava
        assert pool.gate("a1").acquire(blocking=False) is False  # type: ignore[attr-defined]


def _first_token_per_thread(pool: TokenPool, count: int) -> list[str | None]:
    found: list[str | None] = [None] * count
    barrier = threading.Barrier(count)

    def work(index: int) -> None:
        barrier.wait()
        found[index] = pool.usable(10, _NOW, _CORE)

    threads = [threading.Thread(target=work, args=(i,)) for i in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return found


def test_each_thread_gets_its_own_token_lane() -> None:
    pool = TokenPool(["a", "b", "c"])

    assert sorted(t for t in _first_token_per_thread(pool, 3) if t) == ["a", "b", "c"]


def test_lanes_start_with_one_token_per_account() -> None:
    pool = TokenPool(["a1", "a2", "b1"], {"a1": "A", "a2": "A", "b1": "B"})

    assert sorted(t for t in _first_token_per_thread(pool, 2) if t) == ["a1", "b1"]


def test_a_thread_borrows_the_next_token_when_its_lane_is_empty() -> None:
    pool = TokenPool(["a", "b"])
    pool.record("a", _CORE, remaining=0, reset_at=_LATER)

    assert pool.usable(10, _NOW, _CORE) == "b"
