from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.frozen_layout import FrozenLayout, FrozenModule
from revarq.domain.models.import_edges import UnresolvedKind
from revarq.domain.models.language import Language
from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.snapshot_extraction import SnapshotExtraction, UnresolvedImport
from revarq.domain.rules.structure_measurement import PilotTimings, measure_structure

REPO = RepoId("o", "r")
PILOT = PilotTimings(extraction_seconds=3.0, diff_checked=20, diff_matches=19)


def _layout() -> FrozenLayout:
    rule = ModuleRule.PYTHON_SUBPACKAGE
    return FrozenLayout(
        Language.PYTHON,
        ("pkg",),
        (
            FrozenModule("a", "pkg/a", rule),
            FrozenModule("b", "pkg/b", rule),
            FrozenModule("c", "pkg/c", rule),
        ),
    )


LAST = (
    "pkg/a/x.py",
    "pkg/a/y.py",
    "pkg/b/z.py",
    "pkg/c/w.py",
    "pkg/a/test_x.py",
    "README.md",
)
FIRST = ("pkg/a/x.py", "pkg/b/z.py")


def _extraction() -> SnapshotExtraction:
    return SnapshotExtraction(
        "grimp",
        (
            FileEdge("pkg/a/x.py", "pkg/a/y.py"),
            FileEdge("pkg/a/x.py", "pkg/b/z.py"),
            FileEdge("pkg/b/z.py", "pkg/c/w.py"),
            FileEdge("pkg/a/x.py", "pkg/a/test_x.py"),
            FileEdge("pkg/a/x.py", "gone.py"),
        ),
        (
            UnresolvedImport("pkg/c/w.py", UnresolvedKind.WORKSPACE, "pkg.missing"),
            UnresolvedImport("pkg/a/y.py", UnresolvedKind.ALIAS, "@/x"),
            UnresolvedImport("pkg/a/y.py", UnresolvedKind.EXTERNAL, "numpy"),
        ),
    )


def test_counts_modules_files_and_edges_of_the_last_snapshot() -> None:
    measures = measure_structure(REPO, _layout(), LAST, FIRST, _extraction(), PILOT)

    assert measures.module_count == 3
    assert (measures.production_files, measures.largest_module_files) == (4, 2)
    assert (measures.measured_edges, measures.cross_edges) == (3, 2)
    assert measures.retained_modules == 2
    assert (measures.extraction_seconds, measures.diff_checked, measures.diff_matches) == (
        3.0,
        20,
        19,
    )


def test_edge_coverage_counts_workspace_misses_as_files_without_edge() -> None:
    measures = measure_structure(REPO, _layout(), LAST, FIRST, _extraction(), PILOT)

    # x e z têm aresta de saída; w só tem import interno sem arquivo
    assert (measures.files_with_internal_import, measures.files_with_out_edge) == (3, 2)


def test_unresolved_counts_workspace_and_alias_but_not_external() -> None:
    measures = measure_structure(REPO, _layout(), LAST, FIRST, _extraction(), PILOT)

    assert measures.unresolved_imports == 2


def test_no_edges_gives_zero_counts() -> None:
    empty = SnapshotExtraction("grimp", (), ())

    measures = measure_structure(REPO, _layout(), LAST, FIRST, empty, PILOT)

    assert (measures.measured_edges, measures.cross_edges, measures.unresolved_imports) == (0, 0, 0)
    assert measures.edge_coverage == 1.0
