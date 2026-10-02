from datetime import UTC, datetime, timedelta

import pytest

from revarq.adapters.github.http.token_pool import TokenPool
from revarq.domain.errors import ConfigurationError, ContractViolation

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
