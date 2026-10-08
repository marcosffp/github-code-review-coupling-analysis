"""Testes do extrator de snapshot de Python (grimp mais o resolvedor puro, só para o registro).

O grimp é falso aqui (devolve as arestas dadas); a leitura dos arquivos e a resolução dos imports
são reais. O que NÃO é verificado: a saída do grimp de verdade (veja ``test_grimp_extractor``).
"""

from pathlib import Path

import pytest

from revarq.adapters.extractors.python_snapshot_extractor import PythonSnapshotExtractor
from revarq.domain.errors import PermanentError
from revarq.domain.models.extraction import Extraction
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.import_edges import UnresolvedKind
from revarq.domain.models.snapshot_extraction import UnresolvedImport
from tests.fakes.tree_builders import plain_tree


class _Grimp:
    def __init__(self, edges: tuple[FileEdge, ...] = (), error: Exception | None = None) -> None:
        self._edges = edges
        self._error = error
        self.calls: list[tuple[Path, tuple[str, ...]]] = []

    def extract(self, root: Path, files: tuple[str, ...]) -> Extraction:
        self.calls.append((root, files))
        if self._error is not None:
            raise self._error
        return Extraction("grimp 3.0", self._edges, unresolved=7)


def test_edges_and_tool_come_from_grimp_untouched(tmp_path: Path) -> None:
    files = plain_tree(tmp_path, {"src/pkg/__init__.py": "", "src/pkg/a.py": ""})
    edge = FileEdge("src/pkg/a.py", "src/pkg/__init__.py")
    grimp = _Grimp((edge,))

    extraction = PythonSnapshotExtractor(grimp).extract(tmp_path, files)

    assert extraction.edges == (edge,)
    assert extraction.tool == "grimp 3.0"
    assert grimp.calls == [(tmp_path, files)]


def test_a_clean_tree_has_an_empty_log_not_a_missing_one(tmp_path: Path) -> None:
    files = plain_tree(
        tmp_path,
        {
            "src/pkg/__init__.py": "",
            "src/pkg/a.py": "import os\nimport requests\nfrom . import b\n",
            "src/pkg/b.py": "",
        },
    )

    extraction = PythonSnapshotExtractor(_Grimp()).extract(tmp_path, files)

    assert extraction.unresolved == ()


def test_a_relative_import_above_the_package_is_logged_as_workspace(tmp_path: Path) -> None:
    files = plain_tree(
        tmp_path,
        {"src/pkg/__init__.py": "", "src/pkg/a.py": "from ... import x\n"},
    )

    extraction = PythonSnapshotExtractor(_Grimp()).extract(tmp_path, files)

    assert extraction.unresolved == (
        UnresolvedImport("src/pkg/a.py", UnresolvedKind.WORKSPACE, "..."),
    )


def test_files_that_are_not_modules_are_not_read(tmp_path: Path) -> None:
    files = plain_tree(
        tmp_path,
        {"src/pkg/__init__.py": "", "scripts/tool.py": "from ... import x\n", "README.md": ""},
    )

    extraction = PythonSnapshotExtractor(_Grimp()).extract(tmp_path, files)

    assert extraction.unresolved == ()


def test_a_file_that_cannot_be_read_is_skipped(tmp_path: Path) -> None:
    files = (*plain_tree(tmp_path, {"src/pkg/__init__.py": ""}), "src/pkg/gone.py")

    extraction = PythonSnapshotExtractor(_Grimp()).extract(tmp_path, files)

    assert extraction.unresolved == ()


def test_a_file_with_a_syntax_error_adds_nothing(tmp_path: Path) -> None:
    files = plain_tree(tmp_path, {"src/pkg/__init__.py": "", "src/pkg/a.py": "def (:\n"})

    extraction = PythonSnapshotExtractor(_Grimp()).extract(tmp_path, files)

    assert extraction.unresolved == ()


def test_a_huge_file_is_skipped(tmp_path: Path) -> None:
    files = plain_tree(tmp_path, {"src/pkg/__init__.py": "", "src/pkg/a.py": "from ... import x\n"})

    extraction = PythonSnapshotExtractor(_Grimp(), max_file_bytes=4).extract(tmp_path, files)

    assert extraction.unresolved == ()


def test_a_grimp_failure_propagates(tmp_path: Path) -> None:
    grimp = _Grimp(error=PermanentError("syntax error"))

    with pytest.raises(PermanentError, match="syntax error"):
        PythonSnapshotExtractor(grimp).extract(tmp_path, ())
