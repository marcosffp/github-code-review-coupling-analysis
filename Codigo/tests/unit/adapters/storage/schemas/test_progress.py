from datetime import UTC, datetime

from revarq.adapters.storage.schemas.progress import PROGRESS_SCHEMA
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus


def test_header_and_location() -> None:
    assert PROGRESS_SCHEMA.header == ("etapa", "unidade", "status", "atualizado_em", "motivo")
    assert PROGRESS_SCHEMA.key == ("etapa", "unidade")
    assert (PROGRESS_SCHEMA.name, PROGRESS_SCHEMA.folder) == ("progresso", "logs")


def test_round_trip() -> None:
    record = ProgressRecord(
        stage="collect-prs",
        unit="psf__requests",
        status=ProgressStatus.FAILURE,
        updated_at=datetime(2026, 1, 1, tzinfo=UTC),
        reason="HTTP 404",
    )

    assert PROGRESS_SCHEMA.decode(PROGRESS_SCHEMA.encode(record)) == record


def test_missing_reason_is_empty_cell() -> None:
    record = ProgressRecord(
        stage="collect-prs",
        unit="psf__requests",
        status=ProgressStatus.OK,
        updated_at=datetime(2026, 1, 1, tzinfo=UTC),
        reason=None,
    )

    row = PROGRESS_SCHEMA.encode(record)

    assert row["motivo"] == ""
    assert PROGRESS_SCHEMA.decode(row) == record
