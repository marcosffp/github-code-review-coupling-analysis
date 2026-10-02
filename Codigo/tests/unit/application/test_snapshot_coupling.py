from pathlib import Path

from revarq.application.code_snapshot import CodeSnapshot
from revarq.application.snapshot_coupling import module_coupling, production_edges
from revarq.domain.metrics.coupling_aggregator import ModuleCoupling
from revarq.domain.models.extraction import Extraction
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.rules.python_production_files import PythonProductionFiles

_SNAPSHOT = CodeSnapshot(
    root=Path("/work/alpha"),
    files=("a/x.py", "b/y.py", "c/z.py", "tests/test_x.py"),
    layout=ModuleLayout({"a": "a", "b": "b", "c": "c"}),
)


class _Extractor:
    def __init__(self, extraction: Extraction) -> None:
        self._extraction = extraction
        self.calls: list[tuple[Path, tuple[str, ...]]] = []

    def extract(self, root: Path, files: tuple[str, ...]) -> Extraction:
        self.calls.append((root, files))
        return self._extraction


def test_production_edges_runs_the_extractor_on_the_snapshot() -> None:
    extractor = _Extractor(Extraction("tool", ()))

    production_edges(_SNAPSHOT, extractor, PythonProductionFiles())

    assert extractor.calls == [(_SNAPSHOT.root, _SNAPSHOT.files)]


def test_production_edges_drops_test_edges_and_keeps_tool_and_unresolved() -> None:
    raw = Extraction(
        "tool-1.0",
        (FileEdge("a/x.py", "b/y.py"), FileEdge("tests/test_x.py", "a/x.py")),
        unresolved=3,
    )

    result = production_edges(_SNAPSHOT, _Extractor(raw), PythonProductionFiles())

    assert result == Extraction("tool-1.0", (FileEdge("a/x.py", "b/y.py"),), 3)


def test_production_edges_drops_edges_to_untracked_files() -> None:
    raw = Extraction("tool", (FileEdge("a/x.py", "b/y.py"), FileEdge("a/x.py", "b/ghost.py")))

    result = production_edges(_SNAPSHOT, _Extractor(raw), PythonProductionFiles())

    assert result.edges == (FileEdge("a/x.py", "b/y.py"),)


def test_module_coupling_counts_distinct_neighbours() -> None:
    edges = (FileEdge("a/x.py", "b/y.py"), FileEdge("c/z.py", "b/y.py"))

    result = module_coupling(_SNAPSHOT, edges)

    assert result == {
        "a": ModuleCoupling(0, 1, 1.0),
        "b": ModuleCoupling(2, 0, 0.0),
        "c": ModuleCoupling(0, 1, 1.0),
    }


def test_module_coupling_lists_modules_without_edges_with_empty_instability() -> None:
    result = module_coupling(_SNAPSHOT, (FileEdge("a/x.py", "b/y.py"),))

    assert result["c"] == ModuleCoupling(0, 0, None)


def test_module_coupling_is_sorted_by_module() -> None:
    result = module_coupling(_SNAPSHOT, ())

    assert list(result) == ["a", "b", "c"]
