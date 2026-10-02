from pathlib import Path

from revarq.domain.models.extraction import Extraction
from revarq.domain.models.file_edge import FileEdge
from revarq.ports.dependency_extractor import DependencyExtractor


class _SingleEdgeExtractor:
    def extract(self, root: Path, files: tuple[str, ...]) -> Extraction:
        return Extraction("fake 1.0", (FileEdge(files[0], files[1]),))


def test_structural_implementation_satisfies_port() -> None:
    port: DependencyExtractor = _SingleEdgeExtractor()

    result = port.extract(Path("/work"), ("a.py", "b.py"))

    assert result == Extraction("fake 1.0", (FileEdge("a.py", "b.py"),))


def test_docstring_defines_failures() -> None:
    doc = DependencyExtractor.extract.__doc__ or ""

    assert "PermanentError" in doc
    assert "ConfigurationError" in doc
