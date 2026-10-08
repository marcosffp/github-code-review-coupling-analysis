from pathlib import Path

from revarq.adapters.storage.contract_loader import CsvContractLoader
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schemas.diff_local import DIFF_LOCAL_SCHEMA
from revarq.domain.models.member import Member
from tests.fakes.diff_local_builders import diff_local_row, failed_diff_local_row


def test_the_diff_local_table_is_loaded_into_the_dataset(tmp_path: Path) -> None:
    backend = CsvStorageBackend(tmp_path)
    rows = (diff_local_row(1), failed_diff_local_row(2))
    backend.writer(DIFF_LOCAL_SCHEMA, "P1").overwrite(rows)

    loaded = CsvContractLoader(backend).load(Member.P1, frozenset())

    assert loaded.violations == ()
    assert loaded.dataset.diff_local == rows


def test_a_missing_diff_local_file_is_an_empty_table(tmp_path: Path) -> None:
    loaded = CsvContractLoader(CsvStorageBackend(tmp_path)).load(Member.P1, frozenset())

    assert loaded.violations == ()
    assert loaded.dataset.diff_local == ()


def test_the_csv_lives_in_the_validation_folder(tmp_path: Path) -> None:
    backend = CsvStorageBackend(tmp_path)
    backend.writer(DIFF_LOCAL_SCHEMA, "P1").overwrite([diff_local_row()])

    assert (tmp_path / "validacao" / "diff_local_P1.csv").is_file()


def test_a_duplicate_row_is_reported_under_its_file(tmp_path: Path) -> None:
    backend = CsvStorageBackend(tmp_path)
    backend.writer(DIFF_LOCAL_SCHEMA, "P1").overwrite([diff_local_row()])
    path = backend.path_for(DIFF_LOCAL_SCHEMA, "P1")
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join([*lines, lines[1]]) + "\n", encoding="utf-8")

    loaded = CsvContractLoader(backend).load(Member.P1, frozenset())

    assert [(v.rule, v.file) for v in loaded.violations] == [("duplicate_key", "diff_local.csv")]
