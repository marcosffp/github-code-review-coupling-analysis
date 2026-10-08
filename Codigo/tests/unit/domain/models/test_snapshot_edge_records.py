from typing import Any

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.import_edges import UnresolvedKind
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.snapshot_edge_record import SnapshotEdgeKind
from revarq.domain.models.snapshot_extraction import SnapshotExtraction, UnresolvedImport
from revarq.domain.models.snapshot_graph import SnapshotGraph
from tests.fakes.snapshot_edge_builders import edge_row, full_log, log_row, module_count_row


def test_the_kind_follows_from_the_two_modules() -> None:
    assert SnapshotEdgeKind.of("a", "a") is SnapshotEdgeKind.INTRA
    assert SnapshotEdgeKind.of("a", "b") is SnapshotEdgeKind.BETWEEN
    assert SnapshotEdgeKind.of(None, "b") is SnapshotEdgeKind.IGNORED
    assert SnapshotEdgeKind.of("a", None) is SnapshotEdgeKind.IGNORED
    assert SnapshotEdgeKind.of(None, None) is SnapshotEdgeKind.IGNORED


def test_the_values_are_the_ones_of_the_contract() -> None:
    assert [kind.value for kind in SnapshotEdgeKind] == ["intra", "entre", "ignorada"]


@pytest.mark.parametrize(
    "overrides",
    [
        {"window": 0},
        {"source_file": "/abs.py"},
        {"extractor": " "},
        {"kind": SnapshotEdgeKind.INTRA},
        {"kind": SnapshotEdgeKind.IGNORED},
        {"target_module": None},
        {"source_module": " "},
    ],
)
def test_an_edge_row_that_contradicts_its_modules_is_refused(overrides: dict[str, Any]) -> None:
    with pytest.raises(ContractViolation):
        edge_row(**overrides)


def test_an_ignored_edge_has_a_module_on_at_most_one_end() -> None:
    row = edge_row(target_module=None, kind=SnapshotEdgeKind.IGNORED)

    assert row.target_module is None


@pytest.mark.parametrize(
    "overrides",
    [{"count": -1}, {"window": 0}, {"count": 1, "examples": ("a", "b")}, {"examples": ("a",)}],
)
def test_an_invalid_log_row_is_refused(overrides: dict[str, Any]) -> None:
    with pytest.raises(ContractViolation):
        log_row(**overrides)


def test_a_module_count_row_refuses_negative_counts() -> None:
    with pytest.raises(ContractViolation):
        module_count_row(file_count=-1)


def test_the_extraction_sorts_and_dedups() -> None:
    first = UnresolvedImport("b.ts", UnresolvedKind.ALIAS, "@/x")
    second = UnresolvedImport("a.ts", UnresolvedKind.EXTERNAL, "react")
    extraction = SnapshotExtraction(
        "tool",
        (FileEdge("b.py", "c.py"), FileEdge("a.py", "c.py"), FileEdge("a.py", "c.py")),
        (first, second, first),
    )

    assert extraction.edges == (FileEdge("a.py", "c.py"), FileEdge("b.py", "c.py"))
    assert extraction.unresolved == (second, first)


def test_an_extraction_may_report_no_log() -> None:
    assert SnapshotExtraction("tool", ()).unresolved is None


def test_an_unresolved_import_needs_a_relative_source_and_a_specifier() -> None:
    with pytest.raises(ContractViolation):
        UnresolvedImport("/abs.ts", UnresolvedKind.ALIAS, "x")
    with pytest.raises(ContractViolation):
        UnresolvedImport("a.ts", UnresolvedKind.ALIAS, " ")


def test_a_graph_needs_the_three_log_rows() -> None:
    repo = RepoId.from_full_name("o/r")

    graph = SnapshotGraph(repo, 24, (edge_row(),), full_log(), (module_count_row(),))

    assert [row.kind for row in graph.unresolved] == list(UnresolvedKind)
    with pytest.raises(ContractViolation, match="unresolved"):
        SnapshotGraph(repo, 24, (edge_row(),), full_log()[:2], ())
    with pytest.raises(ContractViolation, match="unresolved"):
        SnapshotGraph(repo, 24, (), (), ())


def test_a_graph_refuses_rows_of_another_snapshot() -> None:
    repo = RepoId.from_full_name("o/r")

    with pytest.raises(ContractViolation, match="snapshot"):
        SnapshotGraph(repo, 24, (edge_row(window=23),), full_log(), ())
    with pytest.raises(ContractViolation, match="snapshot"):
        SnapshotGraph(repo, 24, (), full_log(full_name="o/x"), ())
    with pytest.raises(ContractViolation, match="snapshot"):
        SnapshotGraph(repo, 24, (), full_log(), (module_count_row(window=2),))
