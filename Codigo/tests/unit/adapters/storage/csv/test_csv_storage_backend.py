from datetime import UTC, datetime
from pathlib import Path

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schemas.progress import PROGRESS_SCHEMA
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus


def test_path_follows_folder_and_suffix_convention(tmp_path: Path) -> None:
    backend = CsvStorageBackend(tmp_path)

    assert backend.path_for(PROGRESS_SCHEMA, "P3") == tmp_path / "logs" / "progresso_P3.csv"


def test_writer_and_reader_share_the_same_file(tmp_path: Path) -> None:
    backend: StorageBackend = CsvStorageBackend(tmp_path)
    record = ProgressRecord(
        stage="collect-prs",
        unit="psf__requests",
        status=ProgressStatus.OK,
        updated_at=datetime(2026, 1, 1, tzinfo=UTC),
    )

    backend.writer(PROGRESS_SCHEMA, "P1").overwrite([record])

    assert backend.reader(PROGRESS_SCHEMA, "P1").read_all() == [record]
