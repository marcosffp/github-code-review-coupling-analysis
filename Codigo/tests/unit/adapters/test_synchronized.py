import threading
import time
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from pathlib import Path

from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.adapters.run_logging.file_run_logger import FileRunLogger
from revarq.adapters.storage.csv.atomic_file_writer import AtomicFileWriter
from revarq.adapters.storage.csv.csv_record_reader import CsvRecordReader
from revarq.adapters.storage.csv.csv_record_writer import CsvRecordWriter
from revarq.adapters.storage.schemas.releases import RELEASES_SCHEMA
from revarq.adapters.synchronized import (
    SynchronizedProgressStore,
    SynchronizedRecordReader,
    SynchronizedRecordWriter,
    SynchronizedRunLogger,
)
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.threads import run_in_threads

_THREADS = 8
_MARKS = 100
_STAGE = "collect-prs"


class _OverlapProbe:
    """Mede quantas threads estão dentro de um mesmo trecho ao mesmo tempo."""

    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._inside = 0
        self.max_inside = 0

    def enter(self) -> None:
        with self._guard:
            self._inside += 1
            self.max_inside = max(self.max_inside, self._inside)
        time.sleep(0)  # só cede a vez a outras threads; nenhum resultado depende de tempo

    def leave(self) -> None:
        with self._guard:
            self._inside -= 1


class _PlainWriter:
    """Escritor sem métodos opcionais."""

    def __init__(self, probe: _OverlapProbe | None = None) -> None:
        self._probe = probe
        self.stored: list[int] = []

    def replace_matching(self, predicate: Callable[[int], bool], records: Iterable[int]) -> None:
        self._touch(records)

    def overwrite(self, records: Iterable[int]) -> None:
        self._touch(records)

    def _touch(self, records: Iterable[int]) -> None:
        if self._probe is not None:
            self._probe.enter()
        self.stored.extend(records)
        if self._probe is not None:
            self._probe.leave()


class _ManyWriter(_PlainWriter):
    """Escritor com o método opcional ``replace_matching_many``."""

    def replace_matching_many(
        self, predicate: Callable[[int], bool], records: Iterable[int]
    ) -> None:
        self._touch(records)


def _release(repo: str) -> ReleaseRecord:
    return ReleaseRecord(
        repo_id=RepoId.parse(repo),
        release_index=ReleaseIndex(0),
        tag="v1",
        commit_sha=Sha("a" * 40),
        release_date=datetime(2024, 1, 1, tzinfo=UTC),
    )


def _progress_store() -> RecordProgressStore:
    records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
    return RecordProgressStore(records, records, FakeClock())


def test_writer_serializes_calls_and_delegates_everything() -> None:
    probe = _OverlapProbe()
    inner = _PlainWriter(probe)
    writer = SynchronizedRecordWriter(inner)

    def _write(index: int) -> None:
        for round_number in range(_MARKS):
            writer.replace_matching(lambda record: False, [index * _MARKS + round_number])
            writer.overwrite([])

    run_in_threads(_THREADS, _write)

    assert probe.max_inside == 1
    assert sorted(inner.stored) == list(range(_THREADS * _MARKS))


def test_writer_exposes_replace_matching_many_only_when_inner_has_it() -> None:
    probe = _OverlapProbe()
    inner = _ManyWriter(probe)
    rich = SynchronizedRecordWriter(inner)
    plain = SynchronizedRecordWriter(_PlainWriter())

    many = getattr(rich, "replace_matching_many", None)

    assert getattr(plain, "replace_matching_many", None) is None
    assert not hasattr(plain, "replace_matching_many")
    assert callable(many)
    run_in_threads(_THREADS, lambda index: many(lambda record: False, [index]))
    assert probe.max_inside == 1
    assert sorted(inner.stored) == list(range(_THREADS))


def test_lazy_records_that_use_the_wrapper_do_not_deadlock() -> None:
    inner = _ManyWriter()
    writer = SynchronizedRecordWriter(inner)
    many = getattr(writer, "replace_matching_many")  # noqa: B009 - método opcional

    def _lazy(value: int) -> Iterable[int]:
        writer.overwrite([])  # o gerador volta ao decorador: só funciona fora da trava
        yield value

    def _use_each_method(index: int) -> None:
        writer.replace_matching(lambda record: False, _lazy(1))
        writer.overwrite(_lazy(2))
        many(lambda record: False, _lazy(3))

    # a thread auxiliar tem prazo: um deadlock vira falha em vez de travar a suíte
    run_in_threads(1, _use_each_method)

    assert sorted(inner.stored) == [1, 2, 3]


def test_writer_does_not_expose_unrelated_attributes() -> None:
    writer = SynchronizedRecordWriter(_ManyWriter())

    assert not hasattr(writer, "anything_else")
    assert not hasattr(writer, "stored")


def test_csv_writer_keeps_every_record_from_eight_threads(tmp_path: Path) -> None:
    path = tmp_path / "releases_P1.csv"
    writer = SynchronizedRecordWriter(CsvRecordWriter(path, RELEASES_SCHEMA, AtomicFileWriter()))
    repos = [f"owner{index}__repo" for index in range(_THREADS)]

    def _store(index: int) -> None:
        repo = repos[index]
        writer.replace_matching(
            lambda record: record.repo_id == RepoId.parse(repo), [_release(repo)]
        )

    run_in_threads(_THREADS, _store)

    stored = CsvRecordReader(path, RELEASES_SCHEMA).read_all()
    assert sorted(str(record.repo_id) for record in stored) == sorted(repos)
    assert getattr(writer, "replace_matching_many", None) is not None


def test_progress_store_counts_every_mark_from_eight_threads() -> None:
    store = SynchronizedProgressStore(_progress_store())

    def _mark(index: int) -> None:
        for round_number in range(_MARKS):
            store.mark(_STAGE, f"u{index}-{round_number}", ProgressStatus.OK)

    run_in_threads(_THREADS, _mark)

    marked = [
        store.status_of(_STAGE, f"u{index}-{round_number}")
        for index in range(_THREADS)
        for round_number in range(_MARKS)
    ]
    assert marked == [ProgressStatus.OK] * (_THREADS * _MARKS)


def test_progress_store_forwards_reason_and_status() -> None:
    store = SynchronizedProgressStore(_progress_store())

    store.mark(_STAGE, "a", ProgressStatus.FAILURE, "boom")

    assert store.status_of(_STAGE, "a") is ProgressStatus.FAILURE
    assert store.status_of(_STAGE, "never") is None


def test_run_logger_keeps_every_line_whole(tmp_path: Path) -> None:
    path = tmp_path / "run.log"
    logger = SynchronizedRunLogger(FileRunLogger(path, FakeClock()))
    timing = getattr(logger, "timing")  # noqa: B009 - método opcional

    def _log(index: int) -> None:
        for round_number in range(_MARKS):
            logger.info(f"info {index}-{round_number}")
            logger.failure(f"u{index}", f"reason {round_number}")
            timing(_STAGE, f"u{index}", "completed", 0.5)

    run_in_threads(_THREADS, _log)

    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == _THREADS * _MARKS * 3
    levels = [line.split(" ")[1] for line in lines]
    assert sorted(set(levels)) == ["FAILURE", "INFO", "TIMING"]
    assert levels.count("INFO") == _THREADS * _MARKS


def test_run_logger_exposes_timing_only_when_inner_has_it() -> None:
    plain = SynchronizedRunLogger(FakeRunLogger())

    assert getattr(plain, "timing", None) is None
    assert not hasattr(plain, "timing")


def test_run_logger_delegates_to_the_inner_logger() -> None:
    inner = FakeRunLogger()
    logger = SynchronizedRunLogger(inner)

    logger.info("hello")
    logger.failure("u", "why")

    assert inner.infos == ["hello"]
    assert inner.failures == [("u", "why")]


def test_reader_serializes_reads_and_returns_the_records() -> None:
    probe = _OverlapProbe()

    class _Inner:
        def read_all(self) -> list[int]:
            probe.enter()
            probe.leave()
            return [1, 2, 3]

    reader = SynchronizedRecordReader(_Inner())
    results: list[list[int]] = []

    run_in_threads(_THREADS, lambda index: results.append(reader.read_all()))

    assert probe.max_inside == 1
    assert results == [[1, 2, 3]] * _THREADS
