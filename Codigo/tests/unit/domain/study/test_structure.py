import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.study.structure import (
    InstabilityChange,
    between_edges,
    boundary,
    churn_added,
    churn_between,
    mean_instability,
    relative_growth,
    truncate,
)

_MODULES = {
    "a/x.py": "a",
    "a/y.py": "a",
    "b/z.py": "b",
    "c/w.py": "c",
}


def _module_of(path: str) -> str | None:
    return _MODULES.get(path)


_EDGES = [
    ("a/x.py", "a/y.py"),  # dentro
    ("a/x.py", "b/z.py"),  # entre
    ("b/z.py", "c/w.py"),  # entre
    ("a/y.py", "unmapped.py"),  # destino sem módulo
]


def test_between_edges_drop_inside_edges_and_files_without_a_module() -> None:
    assert between_edges(_EDGES, _module_of) == {("a/x.py", "b/z.py"), ("b/z.py", "c/w.py")}


def test_boundary_counts_incoming_and_outgoing_and_sums_to_twice_the_edges() -> None:
    result = boundary(_EDGES, _module_of)

    assert result == {"a": 1, "b": 2, "c": 1}
    assert sum(result.values()) == 2 * len(between_edges(_EDGES, _module_of))


def test_churn_is_the_symmetric_difference_of_the_module_between_edges() -> None:
    before = [("a/x.py", "b/z.py"), ("a/y.py", "c/w.py")]
    after = [("a/x.py", "b/z.py"), ("a/x.py", "c/w.py")]

    assert churn_between(before, after, "a", _module_of) == 2  # saiu y→w, entrou x→w
    assert churn_between(before, before, "a", _module_of) == 0
    assert churn_between(before, after, "b", _module_of) == 0  # b não tem arestas de saída


def test_added_churn_is_the_half_of_the_between_churn_that_creates_edges() -> None:
    before = [("a/x.py", "b/z.py"), ("a/y.py", "c/w.py")]
    after = [("a/x.py", "b/z.py"), ("a/x.py", "c/w.py")]

    assert churn_added(before, after, "a", _module_of) == 1  # só entrou x→w
    assert churn_added(after, before, "a", _module_of) == 1  # no sentido inverso, y→w entra
    assert churn_added(before, before, "a", _module_of) == 0


def test_renamed_files_do_not_count_as_churn() -> None:
    before = [("old/x.py", "b/z.py")]
    after = [("a/x.py", "b/z.py")]

    # sem o mapa, o caminho antigo não tem módulo e a aresta parece nova
    assert churn_between(before, after, "a", _module_of) == 1
    assert churn_between(before, after, "a", _module_of, {"old/x.py": "a/x.py"}) == 0


def test_inside_edges_never_enter_the_between_churn() -> None:
    assert churn_between([], [("a/x.py", "a/y.py")], "a", _module_of) == 0


def test_relative_growth_and_na_when_there_were_no_edges() -> None:
    assert relative_growth(10, 12) == pytest.approx(0.2)
    assert relative_growth(10, 5) == pytest.approx(-0.5)
    assert relative_growth(0, 5) is None
    with pytest.raises(ContractViolation):
        relative_growth(-1, 2)


def test_mean_instability_ignores_undefined_modules() -> None:
    assert mean_instability([(1, 3), (3, 1), (0, 0)]) == pytest.approx(0.5)
    assert mean_instability([(0, 0)]) is None
    assert InstabilityChange(0.4, 0.5).value == pytest.approx(0.1)
    assert InstabilityChange(None, 0.5).value is None


def test_truncate_clips_to_the_one_and_ninety_ninth_percentiles() -> None:
    values = [float(n) for n in range(101)] + [1000.0]

    clipped = truncate(values)

    assert max(clipped) < 1000.0
    assert min(clipped) > 0.0
    assert len(clipped) == len(values)
    assert truncate([]) == []
    assert truncate([5.0]) == [5.0]
