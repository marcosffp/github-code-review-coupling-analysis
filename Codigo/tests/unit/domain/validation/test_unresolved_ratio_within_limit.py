import math

from revarq.domain.models.language import Language
from revarq.domain.models.snapshot_edge_record import SnapshotEdgeKind
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.extractability import extractability_rows
from revarq.domain.validation.unresolved_ratio_within_limit import UnresolvedRatioWithinLimit
from tests.fakes.contract_builders import dataset, repository
from tests.fakes.snapshot_edge_builders import edge_row, full_log, module_count_row


def _data(
    edges: int, window: int = 24, full_name: str = "o/r", **counts: int
) -> dict[str, tuple[object, ...]]:
    return {
        "snapshot_edges": tuple(
            edge_row(f"src/pkg/a{i}.py", "src/pkg/api/b.py", full_name, window)
            for i in range(edges)
        ),
        "unresolved_imports": full_log(full_name, window, **counts),
        "snapshot_modules": (module_count_row("core", 1, full_name, window),),
    }


def _dataset(**tables: tuple[object, ...]) -> ContractDataset:
    return dataset(repositories=(repository(),), **tables)


def test_the_code_is_the_task_name() -> None:
    assert UnresolvedRatioWithinLimit.code == "unresolved_ratio_within_limit"


def test_a_dataset_without_snapshot_edges_passes() -> None:
    assert UnresolvedRatioWithinLimit(0.3).check(dataset()) == []


def test_a_ratio_at_the_limit_passes_and_above_it_fails() -> None:
    passing = _dataset(**_data(10, workspace=3))
    failing = _dataset(**_data(10, workspace=2, alias=2))

    assert UnresolvedRatioWithinLimit(0.3).check(passing) == []
    [violation] = UnresolvedRatioWithinLimit(0.3).check(failing)
    assert (violation.rule, violation.file, violation.key) == (
        "unresolved_ratio_within_limit",
        "nao_resolvidos.csv",
        "o__r",
    )
    assert "4/10" in violation.message
    assert "0.3" in violation.message


def test_external_imports_do_not_count_in_the_ratio() -> None:
    data = _dataset(**_data(2, externo=500))

    assert UnresolvedRatioWithinLimit(0.3).check(data) == []


def test_ignored_edges_are_not_measured_edges() -> None:
    tables = _data(0, workspace=1)
    tables["snapshot_edges"] = (
        edge_row(source_module=None, kind=SnapshotEdgeKind.IGNORED),
        edge_row(
            "src/pkg/z.py",
            "src/pkg/api/b.py",
            source_module="pkg.api",
            kind=SnapshotEdgeKind.INTRA,
            target_module="pkg.api",
        ),
    )

    [row] = extractability_rows(_dataset(**tables))

    assert row.measured_edges == 1
    assert row.unresolved == 1


def test_unresolved_imports_with_no_measured_edge_fail() -> None:
    [violation] = UnresolvedRatioWithinLimit(0.3).check(_dataset(**_data(0, workspace=1)))

    assert "0 measured edges" in violation.message


def test_no_unresolved_and_no_edge_is_not_a_violation() -> None:
    assert UnresolvedRatioWithinLimit(0.3).check(_dataset(**_data(0))) == []


def test_the_ratio_is_pooled_over_the_snapshots_of_the_repository() -> None:
    first = _data(10, window=1, workspace=5)
    second = _data(30, window=2)
    tables = {key: (*first[key], *second[key]) for key in first}

    [row] = extractability_rows(_dataset(**tables))

    assert (row.snapshots, row.measured_edges, row.unresolved) == (2, 40, 5)
    assert row.ratio == 5 / 40
    assert UnresolvedRatioWithinLimit(0.3).check(_dataset(**tables)) == []


def test_a_snapshot_with_edges_but_no_log_is_a_violation() -> None:
    tables = _data(5)
    tables["unresolved_imports"] = ()

    [violation] = UnresolvedRatioWithinLimit(0.3).check(_dataset(**tables))

    assert "no unresolved-imports log" in violation.message
    assert "W24" in violation.message


def test_a_snapshot_with_an_incomplete_log_is_a_violation() -> None:
    tables = _data(5)
    tables["unresolved_imports"] = full_log()[:2]

    [violation] = UnresolvedRatioWithinLimit(0.3).check(_dataset(**tables))

    assert "unresolved-imports log" in violation.message


def test_rows_carry_the_language_and_the_split_by_kind() -> None:
    [row] = extractability_rows(_dataset(**_data(4, workspace=1, alias=2, externo=7)))

    assert row.language is Language.PYTHON
    assert (row.workspace, row.alias, row.external) == (1, 2, 7)
    assert row.ratio == 3 / 4


def test_the_ratio_is_undefined_without_anything_to_measure_and_infinite_without_edges() -> None:
    [empty] = extractability_rows(_dataset(**_data(0)))
    [broken] = extractability_rows(_dataset(**_data(0, alias=1)))

    assert empty.ratio is None
    assert broken.ratio == math.inf


def test_rows_are_ordered_by_repository() -> None:
    first = _data(1, full_name="b/b")
    second = _data(1, full_name="a/a")
    tables = {key: (*first[key], *second[key]) for key in first}

    rows = extractability_rows(dataset(**tables))

    assert [row.repo_id.value for row in rows] == ["a__a", "b__b"]
    assert rows[0].language is None
