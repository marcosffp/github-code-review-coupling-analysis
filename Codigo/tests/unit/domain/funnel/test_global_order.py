import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.funnel.global_order import global_order, prefix_stop

_IDS = [f"o/r{i}" for i in range(50)]


def test_order_is_deterministic_and_input_order_independent() -> None:
    assert global_order(42, _IDS) == global_order(42, reversed(_IDS))
    assert global_order(42, _IDS) != global_order(43, _IDS)
    assert sorted(global_order(42, _IDS)) == sorted(_IDS)


def test_order_deduplicates() -> None:
    assert len(global_order(42, [*_IDS, *_IDS])) == 50


def test_widening_the_list_keeps_relative_order_of_seen_repos() -> None:
    small = global_order(42, _IDS[:30])
    wide = global_order(42, _IDS)
    assert [r for r in wide if r in set(small)] == list(small)


def test_prefix_stops_at_target_when_all_members_final() -> None:
    order = ["a", "b", "c", "d"]
    decisions = {"a": "ELEGIVEL", "b": "NAO_ELEGIVEL", "c": "ELEGIVEL", "d": "ELEGIVEL"}
    assert prefix_stop(order, decisions, 2) == ("a", "b", "c")


def test_out_of_order_finish_does_not_close_the_prefix() -> None:
    order = ["a", "b", "c", "d"]
    decisions = {"a": "ELEGIVEL", "b": None, "c": "ELEGIVEL", "d": "ELEGIVEL"}
    assert prefix_stop(order, decisions, 2) is None


def test_not_reached_or_unresolved_members_keep_collecting() -> None:
    order = ["a", "b"]
    assert prefix_stop(order, {"a": "ELEGIVEL", "b": "NAO_ELEGIVEL"}, 2) is None
    assert prefix_stop(order, {"a": "ELEGIVEL", "b": "INDETERMINADO"}, 1) == ("a",)


def test_target_must_be_positive() -> None:
    with pytest.raises(ContractViolation):
        prefix_stop(["a"], {}, 0)
