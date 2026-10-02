from datetime import UTC, datetime

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus


def test_reason_defaults_to_missing() -> None:
    record = ProgressRecord(
        stage="collect-prs",
        unit="psf__requests",
        status=ProgressStatus.OK,
        updated_at=datetime(2026, 1, 1, tzinfo=UTC),
    )

    assert record.reason is None


def test_rejects_naive_timestamp() -> None:
    with pytest.raises(ContractViolation, match="updated_at"):
        ProgressRecord(
            stage="collect-prs",
            unit="psf__requests",
            status=ProgressStatus.OK,
            updated_at=datetime(2026, 1, 1),  # noqa: DTZ001
        )
