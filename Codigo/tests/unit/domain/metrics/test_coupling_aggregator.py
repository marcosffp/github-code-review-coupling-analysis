import pytest

from revarq.domain.metrics.coupling_aggregator import ModuleCoupling, aggregate_coupling
from revarq.domain.models.module_layout import ModuleLayout

LAYOUT = ModuleLayout({"a": "A", "b": "B", "c": "C"})


def test_distinct_modules_are_counted_per_direction() -> None:
    result = aggregate_coupling([("a/x.py", "b/y.py"), ("a/x.py", "c/z.py")], LAYOUT)

    assert result["A"] == ModuleCoupling(afferent=0, efferent=2, instability=1.0)
    assert result["B"] == ModuleCoupling(afferent=1, efferent=0, instability=0.0)
    assert result["C"] == ModuleCoupling(afferent=1, efferent=0, instability=0.0)


def test_repeated_module_edges_count_once() -> None:
    result = aggregate_coupling([("a/x.py", "b/y.py"), ("a/w.py", "b/v.py")], LAYOUT)

    assert result["A"].efferent == 1
    assert result["B"].afferent == 1


def test_internal_edge_is_ignored() -> None:
    result = aggregate_coupling([("a/x.py", "a/y.py")], LAYOUT)

    assert result["A"] == ModuleCoupling(afferent=0, efferent=0, instability=None)


def test_isolated_module_has_no_instability() -> None:
    result = aggregate_coupling([("a/x.py", "b/y.py")], LAYOUT)

    assert result["C"].instability is None


def test_files_outside_layout_are_ignored() -> None:
    result = aggregate_coupling([("a/x.py", "docs/y.md"), ("tools/t.py", "b/y.py")], LAYOUT)

    assert set(result) == {"A", "B", "C"}
    assert all(coupling.instability is None for coupling in result.values())


def test_all_layout_modules_appear_with_empty_edges() -> None:
    assert set(aggregate_coupling([], LAYOUT)) == {"A", "B", "C"}


def test_mixed_instability_value() -> None:
    result = aggregate_coupling([("a/x.py", "b/y.py"), ("c/z.py", "b/y.py")], LAYOUT)

    assert result["B"].instability == pytest.approx(0.0)
