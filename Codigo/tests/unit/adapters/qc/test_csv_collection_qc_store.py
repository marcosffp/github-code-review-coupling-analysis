from pathlib import Path

import pytest

from revarq.adapters.qc.csv_collection_qc_store import CsvCollectionQcStore
from revarq.domain.errors import ContractViolation
from revarq.domain.models.collection_qc_record import CollectionQcRecord
from revarq.domain.models.repo_id import RepoId
from tests.fakes.threads import run_in_threads

_A = RepoId("acme", "a")
_B = RepoId("acme", "b")
_HEADER = (
    "repo_id,prs_no_armazenamento,soma_das_buscas,sobreposicoes_nas_bordas,"
    "buscas_no_teto_de_1000,prs_truncados,prs_anomalos,ok"
)


def _record(repo: RepoId, stored: int = 10, search_sum: int | None = 10) -> CollectionQcRecord:
    return CollectionQcRecord(repo, stored, search_sum, 0, 0, 0, 0)


def test_a_missing_file_reads_as_no_records(tmp_path: Path) -> None:
    assert CsvCollectionQcStore(tmp_path / "logs" / "qc_coleta_P1.csv").read_all() == []


def test_the_file_has_the_documented_columns_and_the_derived_ok_flag(tmp_path: Path) -> None:
    path = tmp_path / "logs" / "qc_coleta_P1.csv"
    store = CsvCollectionQcStore(path)

    store.save(_record(_A))
    store.save(CollectionQcRecord(_B, 9, 12, 2, 1, 3, 4))

    assert path.read_text(encoding="utf-8").splitlines() == [
        _HEADER,
        "acme__a,10,10,0,0,0,0,1",
        "acme__b,9,12,2,1,3,4,0",
    ]


def test_records_round_trip(tmp_path: Path) -> None:
    store = CsvCollectionQcStore(tmp_path / "qc.csv")
    records = [CollectionQcRecord(_A, 9, 12, 2, 1, 3, 4), _record(_B, search_sum=None)]
    for record in records:
        store.save(record)

    assert store.read_all() == records


def test_an_unknown_search_sum_is_written_as_na_and_is_not_ok(tmp_path: Path) -> None:
    path = tmp_path / "qc.csv"

    CsvCollectionQcStore(path).save(_record(_A, search_sum=None))

    assert path.read_text(encoding="utf-8").splitlines()[1] == "acme__a,10,NA,0,0,0,0,0"


def test_saving_a_repository_again_replaces_its_row_and_keeps_the_others(tmp_path: Path) -> None:
    store = CsvCollectionQcStore(tmp_path / "qc.csv")
    store.save(_record(_B))
    store.save(_record(_A, stored=1, search_sum=1))

    store.save(_record(_A, stored=2, search_sum=2))

    assert [(r.repo_id, r.stored_prs) for r in store.read_all()] == [(_A, 2), (_B, 10)]


def test_no_temporary_file_is_left_behind(tmp_path: Path) -> None:
    store = CsvCollectionQcStore(tmp_path / "logs" / "qc.csv")

    store.save(_record(_A))

    assert [path.name for path in (tmp_path / "logs").iterdir()] == ["qc.csv"]


def test_a_foreign_header_is_a_contract_violation(tmp_path: Path) -> None:
    path = tmp_path / "qc.csv"
    path.write_text("a,b\n1,2\n", encoding="utf-8")

    with pytest.raises(ContractViolation, match="header"):
        CsvCollectionQcStore(path).read_all()


def test_a_malformed_row_is_a_contract_violation(tmp_path: Path) -> None:
    path = tmp_path / "qc.csv"
    path.write_text(f"{_HEADER}\nacme__a,x,1,0,0,0,0,1\n", encoding="utf-8")

    with pytest.raises(ContractViolation, match="acme__a"):
        CsvCollectionQcStore(path).read_all()


def test_concurrent_saves_of_different_repositories_lose_no_row(tmp_path: Path) -> None:
    store = CsvCollectionQcStore(tmp_path / "qc.csv")
    repos = [RepoId("acme", f"r{index}") for index in range(8)]

    run_in_threads(8, lambda index: store.save(_record(repos[index])))

    assert {record.repo_id for record in store.read_all()} == set(repos)
