import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.import_edges import OutEdges, Unresolved, UnresolvedKind


def test_out_edges_sorts_and_deduplicates_and_drops_self_edges() -> None:
    result = OutEdges(
        "src/a.ts",
        targets=("src/c.ts", "src/b.ts", "src/c.ts", "src/a.ts"),
        unresolved=(
            Unresolved(UnresolvedKind.EXTERNAL, "zod"),
            Unresolved(UnresolvedKind.ALIAS, "@/x"),
            Unresolved(UnresolvedKind.EXTERNAL, "zod"),
        ),
    )

    assert result.targets == ("src/b.ts", "src/c.ts")
    assert result.unresolved == (
        Unresolved(UnresolvedKind.ALIAS, "@/x"),
        Unresolved(UnresolvedKind.EXTERNAL, "zod"),
    )
    assert result.error is None


def test_edges_are_file_edges_from_the_source() -> None:
    result = OutEdges("a.py", ("b.py",), ())

    assert result.edges() == (FileEdge("a.py", "b.py"),)


def test_kinds_use_the_protocol_names() -> None:
    assert [kind.value for kind in UnresolvedKind] == ["workspace", "alias", "externo"]


def test_source_must_be_a_canonical_relative_path() -> None:
    with pytest.raises(ContractViolation):
        OutEdges("/abs/a.py", (), ())


def test_example_must_not_be_blank() -> None:
    with pytest.raises(ContractViolation):
        Unresolved(UnresolvedKind.ALIAS, " ")
