from datetime import UTC, datetime, timedelta, timezone

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.timestamps import parse_utc_iso, require_aware, to_utc_iso


def test_to_utc_iso_converts_offset_to_utc() -> None:
    brasilia = timezone(timedelta(hours=-3))

    assert to_utc_iso(datetime(2025, 3, 14, 15, 22, 5, tzinfo=brasilia)) == "2025-03-14T18:22:05Z"


def test_parse_utc_iso_returns_aware_datetime() -> None:
    assert parse_utc_iso("2025-03-14T18:22:05Z") == datetime(2025, 3, 14, 18, 22, 5, tzinfo=UTC)


@pytest.mark.parametrize(
    "raw",
    [
        "2025-03-14",
        "2025-03-14T18:22:05",
        "2025-03-14 18:22:05Z",
        "2025-3-14T8:2:5Z",
    ],
)
def test_parse_utc_iso_rejects_other_formats(raw: str) -> None:
    with pytest.raises(ContractViolation):
        parse_utc_iso(raw)


def test_require_aware_rejects_naive_datetime() -> None:
    with pytest.raises(ContractViolation, match="merged_at"):
        require_aware(datetime(2025, 1, 1), "merged_at")  # noqa: DTZ001


def test_to_utc_iso_rejects_naive_datetime() -> None:
    with pytest.raises(ContractViolation):
        to_utc_iso(datetime(2025, 1, 1))  # noqa: DTZ001
