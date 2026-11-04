import pytest

from revarq.domain.errors import PermanentError
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.frozen_layout import FrozenLayout, FrozenModule
from revarq.domain.models.import_edges import UnresolvedKind
from revarq.domain.models.language import Language
from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.snapshot_edge_record import SnapshotEdgeKind
from revarq.domain.models.snapshot_extraction import SnapshotExtraction, UnresolvedImport
from revarq.domain.rules.snapshot_graph_builder import MAX_EXAMPLES, build_snapshot_graph

_REPO = RepoId("o", "r")
_LAYOUT = FrozenLayout(
    Language.PYTHON,
    ("src/pkg",),
    (
        FrozenModule("core", "src/pkg", ModuleRule.PYTHON_CORE),
        FrozenModule("pkg.api", "src/pkg/api", ModuleRule.PYTHON_SUBPACKAGE),
        FrozenModule("pkg.db", "src/pkg/db", ModuleRule.PYTHON_SUBPACKAGE),
    ),
)
_FILES = (
    "src/pkg/__init__.py",
    "src/pkg/cli.py",
    "src/pkg/api/__init__.py",
    "src/pkg/api/views.py",
    "src/pkg/db/models.py",
    "src/pkg/db/tests/test_models.py",
    "tests/test_cli.py",
    "scripts/tool.py",
    "setup.py",
)


def _build(
    edges: list[FileEdge], unresolved: list[UnresolvedImport] | None = None
) -> tuple[
    list[tuple[str, str, str | None, str | None, str]],
    list[tuple[str, int]],
    dict[UnresolvedKind, tuple[int, tuple[str, ...]]],
]:
    extraction = SnapshotExtraction(
        "grimp 3.0", tuple(edges), None if unresolved is None else tuple(unresolved)
    )
    graph = build_snapshot_graph(_REPO, 5, extraction, _FILES, _LAYOUT)
    rows = [
        (e.source_file, e.target_file, e.source_module, e.target_module, e.kind.value)
        for e in graph.edges
    ]
    modules = [(m.module, m.file_count) for m in graph.modules]
    log = {u.kind: (u.count, u.examples) for u in graph.unresolved}
    return rows, modules, log


def test_edges_are_classified_as_intra_between_or_ignored() -> None:
    rows, _, _ = _build(
        [
            FileEdge("src/pkg/cli.py", "src/pkg/api/views.py"),
            FileEdge("src/pkg/api/views.py", "src/pkg/api/__init__.py"),
            FileEdge("src/pkg/api/views.py", "src/pkg/db/models.py"),
        ],
        [],
    )

    assert rows == [
        ("src/pkg/api/views.py", "src/pkg/api/__init__.py", "pkg.api", "pkg.api", "intra"),
        ("src/pkg/api/views.py", "src/pkg/db/models.py", "pkg.api", "pkg.db", "entre"),
        ("src/pkg/cli.py", "src/pkg/api/views.py", "core", "pkg.api", "entre"),
    ]


def test_an_edge_to_a_script_is_dropped_not_stored_as_ignored() -> None:
    rows, _, _ = _build([FileEdge("src/pkg/cli.py", "setup.py")], [])

    assert rows == []


def test_a_production_file_without_a_module_gives_an_ignored_edge() -> None:
    layout = FrozenLayout(
        Language.PYTHON, (), (FrozenModule("pkg.api", "src/pkg/api", ModuleRule.PYTHON_SUBPACKAGE),)
    )
    extraction = SnapshotExtraction(
        "grimp 3.0", (FileEdge("src/pkg/cli.py", "src/pkg/api/views.py"),), ()
    )

    graph = build_snapshot_graph(_REPO, 5, extraction, _FILES, layout)

    [edge] = graph.edges
    assert (edge.source_module, edge.target_module) == (None, "pkg.api")
    assert edge.kind is SnapshotEdgeKind.IGNORED


def test_edges_to_tests_or_untracked_files_are_dropped() -> None:
    rows, _, _ = _build(
        [
            FileEdge("src/pkg/cli.py", "src/pkg/db/tests/test_models.py"),
            FileEdge("tests/test_cli.py", "src/pkg/cli.py"),
            FileEdge("src/pkg/cli.py", "src/pkg/gone.py"),
            FileEdge("src/pkg/cli.py", "scripts/tool.py"),
        ],
        [],
    )

    assert rows == []


def test_every_layout_module_has_a_file_count_even_zero() -> None:
    _, modules, _ = _build([], [])

    assert modules == [("core", 2), ("pkg.api", 2), ("pkg.db", 1)]


def test_a_module_that_has_no_file_in_the_snapshot_counts_zero() -> None:
    extraction = SnapshotExtraction("grimp 3.0", (), ())
    graph = build_snapshot_graph(_REPO, 1, extraction, ("src/pkg/cli.py",), _LAYOUT)

    assert {m.module: m.file_count for m in graph.modules} == {
        "core": 1,
        "pkg.api": 0,
        "pkg.db": 0,
    }


def test_the_log_has_one_row_per_kind_with_counts_and_sorted_examples() -> None:
    unresolved = [
        UnresolvedImport("src/pkg/cli.py", UnresolvedKind.WORKSPACE, "pkg.missing"),
        UnresolvedImport("src/pkg/api/views.py", UnresolvedKind.WORKSPACE, "pkg.missing"),
        UnresolvedImport("src/pkg/api/views.py", UnresolvedKind.ALIAS, "@/x"),
    ]

    _, _, log = _build([], unresolved)

    assert log == {
        UnresolvedKind.WORKSPACE: (2, ("pkg.missing",)),
        UnresolvedKind.ALIAS: (1, ("@/x",)),
        UnresolvedKind.EXTERNAL: (0, ()),
    }


def test_the_log_ignores_imports_of_files_without_a_module() -> None:
    unresolved = [
        UnresolvedImport("tests/test_cli.py", UnresolvedKind.EXTERNAL, "pytest"),
        UnresolvedImport("src/pkg/cli.py", UnresolvedKind.EXTERNAL, "requests"),
    ]

    _, _, log = _build([], unresolved)

    assert log[UnresolvedKind.EXTERNAL] == (1, ("requests",))


def test_examples_are_capped() -> None:
    unresolved = [
        UnresolvedImport("src/pkg/cli.py", UnresolvedKind.EXTERNAL, f"lib{i}")
        for i in range(MAX_EXAMPLES + 3)
    ]

    _, _, log = _build([], unresolved)

    count, examples = log[UnresolvedKind.EXTERNAL]
    assert count == MAX_EXAMPLES + 3
    assert examples == tuple(f"lib{i}" for i in range(MAX_EXAMPLES))


def test_the_tool_name_is_stored_on_every_edge() -> None:
    extraction = SnapshotExtraction(
        "grimp 3.0", (FileEdge("src/pkg/cli.py", "src/pkg/api/views.py"),), ()
    )

    graph = build_snapshot_graph(_REPO, 5, extraction, _FILES, _LAYOUT)

    assert {edge.extractor for edge in graph.edges} == {"grimp 3.0"}


def test_an_extraction_without_the_log_fails_the_snapshot() -> None:
    with pytest.raises(PermanentError, match="unresolved"):
        _build([FileEdge("src/pkg/cli.py", "src/pkg/api/views.py")], None)


def test_the_funnel_and_the_metrics_count_the_same_e_k() -> None:
    """O funil (``IntermediateSnapshots``) conta as linhas ``entre``; as métricas contam os pares
    (origem, destino) distintos das linhas ``entre`` gravadas. Com arestas repetidas na entrada,
    as duas contagens têm de dar o mesmo ``E_k`` (risco do A2 divergir do N analisável)."""
    edges = [
        FileEdge("src/pkg/cli.py", "src/pkg/api/views.py"),
        FileEdge("src/pkg/cli.py", "src/pkg/api/views.py"),  # repetida
        FileEdge("src/pkg/api/views.py", "src/pkg/db/models.py"),
        FileEdge("src/pkg/api/views.py", "src/pkg/db/models.py"),  # repetida
        FileEdge("src/pkg/api/views.py", "src/pkg/api/__init__.py"),
    ]
    extraction = SnapshotExtraction("grimp 3.0", tuple(edges), ())
    graph = build_snapshot_graph(_REPO, 5, extraction, _FILES, _LAYOUT)

    between = [e for e in graph.edges if e.kind is SnapshotEdgeKind.BETWEEN]
    funnel_count = len(between)
    metrics_count = len({(e.source_file, e.target_file) for e in between})

    assert funnel_count == metrics_count == 2
