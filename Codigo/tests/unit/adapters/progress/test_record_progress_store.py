from datetime import UTC, datetime

from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from tests.fakes.fake_clock import FakeClock
from tests.fakes.in_memory_records import InMemoryRecords

_NOW = datetime(2026, 2, 1, tzinfo=UTC)


def _store(records: InMemoryRecords[ProgressRecord]) -> RecordProgressStore:
    return RecordProgressStore(records, records, FakeClock(_NOW))


def test_unknown_unit_has_no_status() -> None:
    assert _store(InMemoryRecords()).status_of("collect-prs", "psf__requests") is None


def test_mark_then_read_status() -> None:
    records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
    store = _store(records)

    store.mark("collect-prs", "psf__requests", ProgressStatus.FAILURE, "HTTP 502")

    assert store.status_of("collect-prs", "psf__requests") is ProgressStatus.FAILURE
    assert records.read_all() == [
        ProgressRecord("collect-prs", "psf__requests", ProgressStatus.FAILURE, _NOW, "HTTP 502")
    ]


def test_marking_again_replaces_previous_entry() -> None:
    records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
    store = _store(records)

    store.mark("collect-prs", "psf__requests", ProgressStatus.FAILURE, "HTTP 502")
    store.mark("collect-prs", "psf__requests", ProgressStatus.OK)

    assert [record.status for record in records.read_all()] == [ProgressStatus.OK]


def test_units_are_scoped_by_stage() -> None:
    store = _store(InMemoryRecords())

    store.mark("collect-prs", "psf__requests", ProgressStatus.OK)

    assert store.status_of("collect-releases", "psf__requests") is None
