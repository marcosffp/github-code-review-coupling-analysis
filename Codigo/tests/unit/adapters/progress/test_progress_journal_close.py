"""Compactação ao fim da execução e casos de borda do journal de progresso."""

import errno
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schemas.progress import PROGRESS_SCHEMA
from revarq.adapters.synchronized import SynchronizedProgressStore
from revarq.domain.models.progress_status import ProgressStatus
from tests.fakes.fake_clock import FakeClock

_NOW = datetime(2026, 2, 1, tzinfo=UTC)


def _path(root: Path) -> Path:
    return CsvStorageBackend(root).path_for(PROGRESS_SCHEMA, "P1")


def _store(root: Path) -> RecordProgressStore:
    backend = CsvStorageBackend(root)
    return RecordProgressStore(
        backend.reader(PROGRESS_SCHEMA, "P1"),
        backend.writer(PROGRESS_SCHEMA, "P1"),
        FakeClock(_NOW),
    )


def _units(root: Path) -> list[str]:
    lines = _path(root).read_text(encoding="utf-8").splitlines()
    return [line.split(",")[1] for line in lines[1:]]


def test_close_sorts_the_file_so_it_does_not_depend_on_completion_order(tmp_path: Path) -> None:
    store = _store(tmp_path)
    for unit in ("c", "a", "b"):
        store.mark("collect-prs", unit, ProgressStatus.OK)
    store.mark("collect-prs", "a", ProgressStatus.FAILURE, "again")

    store.close()

    assert _units(tmp_path) == ["a", "b", "c"]
    assert _path(tmp_path).read_text(encoding="utf-8").splitlines()[1].split(",")[2] == "falha"


def test_close_without_marks_does_not_rewrite_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _store(tmp_path).mark("collect-prs", "a", ProgressStatus.OK)
    store = _store(tmp_path)
    store.status_of("collect-prs", "a")
    replaced: list[object] = []
    monkeypatch.setattr(os, "replace", lambda *args: replaced.append(args))

    store.close()

    assert replaced == []


def test_synchronized_wrapper_forwards_close(tmp_path: Path) -> None:
    shared = SynchronizedProgressStore(_store(tmp_path))
    for unit in ("b", "a"):
        shared.mark("collect-prs", unit, ProgressStatus.OK)

    shared.close()

    assert _units(tmp_path) == ["a", "b"]


def test_a_torn_header_is_discarded_and_the_file_recovers(tmp_path: Path) -> None:
    path = _path(tmp_path)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"etapa,unid")

    _store(tmp_path).mark("collect-prs", "a", ProgressStatus.OK)

    assert _store(tmp_path).status_of("collect-prs", "a") is ProgressStatus.OK


def test_a_failed_append_does_not_glue_the_next_row_onto_a_partial_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = _store(tmp_path)
    store.mark("collect-prs", "a", ProgressStatus.OK)
    real_fsync = os.fsync
    calls: list[int] = []

    def failing_fsync(descriptor: int) -> None:
        calls.append(descriptor)
        if len(calls) == 1:
            # a linha foi escrita pela metade antes do erro
            path = _path(tmp_path)
            path.write_bytes(path.read_bytes()[:-5])
            raise OSError(errno.ENOSPC, "No space left on device")
        real_fsync(descriptor)

    monkeypatch.setattr(os, "fsync", failing_fsync)
    with pytest.raises(OSError, match="No space"):
        store.mark("collect-prs", "b", ProgressStatus.OK)

    store.mark("collect-prs", "c", ProgressStatus.OK)

    reopened = _store(tmp_path)
    assert reopened.status_of("collect-prs", "a") is ProgressStatus.OK
    assert reopened.status_of("collect-prs", "b") is None
    assert reopened.status_of("collect-prs", "c") is ProgressStatus.OK


def test_a_multiline_quoted_reason_and_a_torn_tail_keep_only_the_complete_rows(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    store.mark("collect-prs", "a", ProgressStatus.FAILURE, 'line one\nline "two", three')
    store.mark("collect-prs", "b", ProgressStatus.FAILURE, "first\nsecond\nthird")
    path = _path(tmp_path)
    content = path.read_bytes()
    path.write_bytes(content[: content.rindex(b"second") + 3])

    resumed = _store(tmp_path)

    assert resumed.status_of("collect-prs", "a") is ProgressStatus.FAILURE
    assert resumed.status_of("collect-prs", "b") is None
    records = CsvStorageBackend(tmp_path).reader(PROGRESS_SCHEMA, "P1").read_all()
    assert [r.reason for r in records] == ['line one\nline "two", three']
    resumed.mark("collect-prs", "b", ProgressStatus.OK)
    assert _store(tmp_path).status_of("collect-prs", "b") is ProgressStatus.OK
