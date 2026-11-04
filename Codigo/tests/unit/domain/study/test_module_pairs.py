import pytest

from revarq.domain.study.module_pairs import (
    MODULE_ABSENT,
    SNAPSHOT_UNAVAILABLE,
    SnapshotView,
    instability_of,
    module_pair,
)
from revarq.domain.study.structure import churn_total, within_edges

_MODULES = {"a1": "a", "a2": "a", "b1": "b", "c1": "c", "c2": "c"}


def _module_of(path: str) -> str | None:
    return _MODULES.get(path)


def _view(
    edges: set[tuple[str, str]],
    *,
    usable: bool = True,
    files: dict[str, int] | None = None,
) -> SnapshotView:
    between = frozenset(e for e in edges if _module_of(e[0]) != _module_of(e[1]))
    return SnapshotView(
        usable,
        between,
        frozenset(edges - between),
        files if files is not None else {"a": 2, "b": 1, "c": 2},
    )


def test_instability_counts_distinct_modules_not_files() -> None:
    edges = {("a1", "b1"), ("a2", "b1"), ("c1", "a1"), ("c2", "a1")}

    # a depende só de b (Ce = 1) e c depende de a (Ca = 1): I(a) = 1 / (1 + 1)
    assert instability_of(edges, "a", _module_of) == pytest.approx(0.5)
    assert instability_of(edges, "b", _module_of) == 0.0  # só é usado (Ca = 1)
    assert instability_of(edges, "c", _module_of) == 1.0  # só usa (Ce = 1)
    assert instability_of({("a1", "a2")}, "a", _module_of) is None  # sem aresta entre módulos


def test_churn_is_the_symmetric_difference_of_edges_leaving_the_module() -> None:
    before = _view({("a1", "b1"), ("c1", "a1")})
    after = _view({("a1", "b1"), ("a2", "b1"), ("a1", "c1")})

    pair = module_pair("a", before, after, _module_of)

    # saem de a: antes {a1->b1}; depois {a1->b1, a2->b1, a1->c1}: dif. simétrica = 2
    assert pair.churn_between == 2
    assert pair.na_reason is None
    assert pair.files_before == 2


def test_the_total_churn_adds_the_edges_within_the_module() -> None:
    before = _view({("a1", "b1")})
    after = _view({("a1", "b1"), ("a1", "a2")})

    pair = module_pair("a", before, after, _module_of)

    assert pair.churn_between == 0
    assert pair.churn_total == 1


def test_renamed_files_do_not_count_as_churn() -> None:
    before = _view({("a1", "b1")})
    after = _view({("a2", "b1")})  # a1 foi renomeado para a2 dentro do módulo a

    assert module_pair("a", before, after, _module_of).churn_between == 2
    assert module_pair("a", before, after, _module_of, {"a1": "a2"}).churn_between == 0


def test_delta_i_is_after_minus_before_and_na_without_both() -> None:
    before = _view({("a1", "b1")})  # I(a) = 1
    after = _view({("a1", "b1"), ("c1", "a1")})  # I(a) = 0,5

    assert module_pair("a", before, after, _module_of).delta_i == pytest.approx(-0.5)
    alone = _view({("a1", "a2")})
    assert module_pair("a", alone, after, _module_of).delta_i is None


def test_a_module_missing_from_a_snapshot_or_an_unusable_snapshot_is_na_not_zero() -> None:
    full = _view({("a1", "b1")})
    without_c = _view({("a1", "b1")}, files={"a": 2, "b": 1})
    unusable = _view({("a1", "b1")}, usable=False)

    absent = module_pair("c", full, without_c, _module_of)
    assert (absent.churn_between, absent.na_reason) == (None, MODULE_ABSENT)
    skipped = module_pair("a", full, unusable, _module_of)
    assert (skipped.churn_between, skipped.na_reason) == (None, SNAPSHOT_UNAVAILABLE)


def test_within_and_total_helpers() -> None:
    edges = [("a1", "a2"), ("a1", "b1")]

    assert within_edges(edges, _module_of) == frozenset({("a1", "a2")})
    assert churn_total(edges, [], "a", _module_of) == 2
