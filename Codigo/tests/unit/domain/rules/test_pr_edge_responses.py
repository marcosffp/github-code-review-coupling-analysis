from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.frozen_layout import FrozenLayout, FrozenModule
from revarq.domain.models.language import Language
from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.rules.pr_edge_responses import EdgeKind, edge_kind, layered_responses


def _layout() -> FrozenLayout:
    return FrozenLayout(
        Language.PYTHON,
        scope=("pkg",),
        modules=(
            FrozenModule("core", "pkg", ModuleRule.PYTHON_CORE),
            FrozenModule("pkg.api", "pkg/api", ModuleRule.PYTHON_SUBPACKAGE),
            FrozenModule("pkg.ui", "pkg/ui", ModuleRule.PYTHON_SUBPACKAGE),
        ),
    )


def _edge(source: str, target: str) -> FileEdge:
    return FileEdge(source, target)


def test_an_edge_inside_one_module_is_intra() -> None:
    assert edge_kind(_layout(), _edge("pkg/a.py", "pkg/b.py")) is EdgeKind.WITHIN


def test_an_edge_between_two_modules_is_entre() -> None:
    assert edge_kind(_layout(), _edge("pkg/api/a.py", "pkg/ui/b.py")) is EdgeKind.BETWEEN


def test_an_edge_with_an_end_without_module_is_ignored() -> None:
    layout = _layout()

    assert edge_kind(layout, _edge("pkg/api/a.py", "pkg/ui/test_b.py")) is EdgeKind.IGNORED
    assert edge_kind(layout, _edge("scripts/x.py", "pkg/b.py")) is EdgeKind.IGNORED


def test_no_change_gives_zero_responses() -> None:
    edges = {_edge("pkg/api/a.py", "pkg/ui/b.py")}

    responses = layered_responses(_layout(), edges, edges)

    assert (responses.total, responses.between, responses.within, responses.boundary_delta) == (
        0,
        0,
        0,
        0,
    )


def test_an_added_edge_between_modules_counts_once_in_the_pair() -> None:
    """L19: o piloto somava ce do módulo de origem e ca do de destino (duas vezes)."""
    added = {_edge("pkg/api/a.py", "pkg/ui/b.py")}

    responses = layered_responses(_layout(), set(), added)

    assert responses.between == 1
    assert responses.total == 1
    assert responses.boundary_delta == 1


def test_a_removed_edge_between_modules_lowers_the_boundary_delta() -> None:
    removed = {_edge("pkg/api/a.py", "pkg/ui/b.py")}

    responses = layered_responses(_layout(), removed, set())

    assert (responses.between, responses.boundary_delta) == (1, -1)


def test_intra_edges_change_the_churn_but_not_the_boundary() -> None:
    before = {_edge("pkg/a.py", "pkg/b.py")}
    after = {_edge("pkg/a.py", "pkg/c.py")}

    responses = layered_responses(_layout(), before, after)

    assert (responses.total, responses.within, responses.between) == (2, 2, 0)
    assert responses.boundary_delta == 0


def test_an_edge_kept_on_both_sides_is_not_churn() -> None:
    kept = _edge("pkg/api/a.py", "pkg/ui/b.py")

    responses = layered_responses(_layout(), {kept}, {kept, _edge("pkg/api/a.py", "pkg/ui/c.py")})

    assert responses.total == 1


def test_ignored_edges_are_in_no_response() -> None:
    added = {_edge("pkg/api/a.py", "pkg/ui/test_b.py"), _edge("pkg/api/a.py", "pkg/ui/b.py")}

    responses = layered_responses(_layout(), set(), added)

    assert (responses.total, responses.between, responses.within) == (1, 1, 0)


def test_the_total_is_always_between_plus_within() -> None:
    before = {_edge("pkg/a.py", "pkg/api/x.py"), _edge("pkg/a.py", "pkg/b.py")}
    after = {_edge("pkg/api/y.py", "pkg/ui/z.py"), _edge("pkg/a.py", "pkg/c.py")}

    responses = layered_responses(_layout(), before, after)

    assert responses.total == responses.between + responses.within == 4
    assert abs(responses.boundary_delta) <= responses.between
