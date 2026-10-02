"""Checkpoint persistido através das portas de storage."""

from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from revarq.ports.clock import Clock
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["RecordProgressStore"]


class RecordProgressStore:
    def __init__(
        self,
        reader: RecordReader[ProgressRecord],
        writer: RecordWriter[ProgressRecord],
        clock: Clock,
    ) -> None:
        self._reader = reader
        self._writer = writer
        self._clock = clock

    def status_of(self, stage: str, unit: str) -> ProgressStatus | None:
        record = self._find(stage, unit)
        return None if record is None else record.status

    def mark(
        self, stage: str, unit: str, status: ProgressStatus, reason: str | None = None
    ) -> None:
        entry = ProgressRecord(stage, unit, status, self._clock.now(), reason)
        self._writer.replace_matching(lambda record: _is_unit(record, stage, unit), [entry])

    def _find(self, stage: str, unit: str) -> ProgressRecord | None:
        matches = (record for record in self._reader.read_all() if _is_unit(record, stage, unit))
        return next(matches, None)


def _is_unit(record: ProgressRecord, stage: str, unit: str) -> bool:
    return record.stage == stage and record.unit == unit
