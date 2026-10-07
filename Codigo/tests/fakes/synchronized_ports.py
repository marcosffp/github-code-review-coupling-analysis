"""Portas em memória já protegidas por travas, como o ``Container`` as entrega às etapas."""

from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.adapters.synchronized import (
    SynchronizedProgressStore,
    SynchronizedRecordReader,
    SynchronizedRecordWriter,
    SynchronizedRunLogger,
)
from revarq.domain.models.progress_record import ProgressRecord
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_records import InMemoryRecords

__all__ = ["SharedPorts", "synchronized_reader", "synchronized_writer"]


def synchronized_writer[R](records: InMemoryRecords[R]) -> SynchronizedRecordWriter[R]:
    return SynchronizedRecordWriter(records)


def synchronized_reader[R](records: InMemoryRecords[R]) -> SynchronizedRecordReader[R]:
    return SynchronizedRecordReader(records)


class SharedPorts:
    """Progresso e log seguros para threads, com acesso ao conteúdo para as conferências."""

    def __init__(self) -> None:
        self.progress_records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
        self.inner_logger = FakeRunLogger()
        store = RecordProgressStore(self.progress_records, self.progress_records, FakeClock())
        self.progress = SynchronizedProgressStore(store)
        self.logger = SynchronizedRunLogger(self.inner_logger)

    def progress_snapshot(self) -> list[tuple[str, str, str, str | None]]:
        """Checkpoints em ordem estável, para comparar execuções com ``jobs`` diferentes."""
        return sorted(
            (record.stage, record.unit, record.status.value, record.reason)
            for record in self.progress_records.read_all()
        )

    def failure_snapshot(self) -> list[tuple[str, str]]:
        return sorted(self.inner_logger.failures)
