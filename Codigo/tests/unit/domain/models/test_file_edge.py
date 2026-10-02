import dataclasses

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.file_edge import FileEdge


def test_creates_edge() -> None:
    edge = FileEdge("a/x.py", "b/y.py")

    assert (edge.source, edge.target) == ("a/x.py", "b/y.py")


@pytest.mark.parametrize(
    "path", ["", "/a.py", "a/", "a//b.py", "./a.py", "a/../b.py", "a\\b.py", " "]
)
def test_rejects_invalid_source(path: str) -> None:
    with pytest.raises(ContractViolation, match="source"):
        FileEdge(path, "b.py")


@pytest.mark.parametrize(
    "path", ["", "/a.py", "a/", "a//b.py", "./a.py", "a/../b.py", "a\\b.py", " "]
)
def test_rejects_invalid_target(path: str) -> None:
    with pytest.raises(ContractViolation, match="target"):
        FileEdge("a.py", path)


def test_edges_are_ordered_by_source_then_target() -> None:
    edges = [FileEdge("b", "a"), FileEdge("a", "z"), FileEdge("a", "b")]

    assert sorted(edges) == [FileEdge("a", "b"), FileEdge("a", "z"), FileEdge("b", "a")]


def test_edge_is_frozen() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        FileEdge("a", "b").source = "c"  # type: ignore[misc]


def test_accepts_paths_with_surrounding_whitespace() -> None:
    edge = FileEdge(" a.py", "b.py ")

    assert (edge.source, edge.target) == (" a.py", "b.py ")
