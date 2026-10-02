import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.extraction import Extraction
from revarq.domain.models.file_edge import FileEdge


@pytest.mark.parametrize("tool", ["", "  ", "\t"])
def test_rejects_blank_tool(tool: str) -> None:
    with pytest.raises(ContractViolation, match="tool"):
        Extraction(tool, ())


def test_unresolved_defaults_to_zero() -> None:
    assert Extraction("depends 0.9.7", ()).unresolved == 0


def test_rejects_negative_unresolved() -> None:
    with pytest.raises(ContractViolation, match="unresolved"):
        Extraction("depends 0.9.7", (), unresolved=-1)


def test_edges_list_is_frozen_into_tuple() -> None:
    edges = [FileEdge("a.py", "b.py")]

    extraction = Extraction("depends 0.9.7", edges)  # type: ignore[arg-type]

    assert extraction.edges == (FileEdge("a.py", "b.py"),)
    assert isinstance(extraction.edges, tuple)
