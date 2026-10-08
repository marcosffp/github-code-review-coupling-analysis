from dataclasses import replace

from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.pr_edges_consistency import PrEdgesConsistency
from revarq.domain.validation.pr_edges_cover_the_census import PrEdgesCoverTheCensus
from tests.fakes.contract_builders import pull_request_record
from tests.fakes.detail_builders import file_row
from tests.fakes.pr_edge_builders import (
    failed_pr_edge_row,
    pr_edge_row,
    pr_edge_rows_without_production,
)


def _dataset(
    *, rows: tuple[PullRequestEdgeRecord, ...], window: int | None = 3, files: int = 2
) -> ContractDataset:
    pull_request = pull_request_record(1, fixed_window=window, creates_or_removes_module=False)
    file_rows = tuple(file_row(1, f"src/f{index}.py") for index in range(files))
    return ContractDataset(
        repositories=(),
        releases=(),
        pull_requests=(pull_request,),
        edges=(),
        couplings=(),
        deltas=(),
        files=file_rows,
        pr_edges=rows,
    )


def _cover(dataset: ContractDataset) -> list[tuple[str, str]]:
    return [(v.file, v.key) for v in PrEdgesCoverTheCensus().check(dataset)]


def _consistency(dataset: ContractDataset) -> list[str]:
    return [v.message for v in PrEdgesConsistency().check(dataset)]


def test_a_pull_request_in_the_grid_with_production_files_needs_a_row() -> None:
    assert _cover(_dataset(rows=())) == [("pr_arestas.csv", "o__r#1")]


def test_a_row_satisfies_the_cover_rule_whatever_its_status() -> None:
    assert _cover(_dataset(rows=(pr_edge_row(),))) == []
    assert _cover(_dataset(rows=(failed_pr_edge_row(),))) == []


def test_a_pull_request_outside_the_grid_or_without_production_files_needs_no_row() -> None:
    assert _cover(_dataset(rows=(), window=None)) == []
    assert _cover(_dataset(rows=(), files=0)) == []


def test_a_row_of_a_pull_request_that_does_not_exist_is_reported() -> None:
    dataset = _dataset(rows=(pr_edge_row(), pr_edge_row(9)))

    assert _cover(dataset) == [("pr_arestas.csv", "o__r#9")]


def test_a_consistent_dataset_has_no_violation() -> None:
    assert _consistency(_dataset(rows=(pr_edge_row(),))) == []
    assert _consistency(_dataset(rows=(failed_pr_edge_row(),))) == []


def test_the_total_must_be_between_plus_within() -> None:
    assert _consistency(_dataset(rows=(pr_edge_row(churn_total=5, churn_total_per_file=2.5),))) == [
        "churn_total is 5 but churn_entre + churn_intra is 3"
    ]


def test_the_boundary_delta_is_limited_by_the_between_churn() -> None:
    row = pr_edge_row(boundary_delta=-3, boundary_delta_per_file=-1.5)

    assert _consistency(_dataset(rows=(row,))) == ["delta_fronteira 3 exceeds churn_entre 2"]


def test_per_file_values_must_divide_by_the_production_files() -> None:
    messages = _consistency(_dataset(rows=(pr_edge_row(churn_between_per_file=2.0),)))

    assert messages == [
        "churn_entre_por_arquivo is 2.0 but churn_entre / n_arquivos_producao is 1.0"
    ]


def test_the_production_file_count_must_match_the_file_rows() -> None:
    messages = _consistency(_dataset(rows=(pr_edge_row(production_files=2),), files=3))

    assert messages == ["n_arquivos_producao is 2 but pr_arquivos has 3 production file(s)"]


def test_a_row_without_production_files_conflicts_with_production_file_rows() -> None:
    messages = _consistency(_dataset(rows=(pr_edge_rows_without_production(),)))

    assert messages == [
        "status is sem_arquivos_de_producao but pr_arquivos has 2 production file(s)"
    ]


def test_the_module_mark_and_the_large_flag_must_agree_with_pr_dados() -> None:
    row = pr_edge_row(creates_or_removes_module=True, large=True)

    assert _consistency(_dataset(rows=(row,))) == [
        "cria_ou_remove_modulo is true but pr_dados says false",
        "pr_grande is true but pr_dados says false",
    ]


def test_a_row_may_precede_the_module_mark_in_pr_dados() -> None:
    dataset = _dataset(rows=(pr_edge_row(),))
    pull_request = replace(dataset.pull_requests[0], creates_or_removes_module=None)

    assert _consistency(replace(dataset, pull_requests=(pull_request,))) == []
