"""Checkpoint de progresso em arquivo de acréscimo: custo constante por ``mark``."""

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
from tests.fakes.threads import run_in_threads

_NOW = datetime(2026, 2, 1, tzinfo=UTC)
_HEADER = "etapa,unidade,status,atualizado_em,motivo\n"
_MARKS = 10_000


def _path(root: Path) -> Path:
    return CsvStorageBackend(root).path_for(PROGRESS_SCHEMA, "P1")


def _store(root: Path) -> RecordProgressStore:
    backend = CsvStorageBackend(root)
    return RecordProgressStore(
        backend.reader(PROGRESS_SCHEMA, "P1"),
        backend.writer(PROGRESS_SCHEMA, "P1"),
        FakeClock(_NOW),
    )


class _IoSpy:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.opens: list[str] = []
        self.fsyncs = 0
        self.replaces = 0
        original_open = Path.open
        original_replace = os.replace

        def spy_open(path: Path, mode: str = "r", *args: object, **kwargs: object) -> object:
            self.opens.append(mode)
            return original_open(path, mode, *args, **kwargs)  # type: ignore[call-overload]

        def spy_fsync(_descriptor: int) -> None:
            self.fsyncs += 1

        def spy_replace(source: object, target: object) -> None:
            self.replaces += 1
            original_replace(source, target)  # type: ignore[arg-type]

        monkeypatch.setattr(Path, "open", spy_open)
        monkeypatch.setattr(os, "fsync", spy_fsync)
        monkeypatch.setattr(os, "replace", spy_replace)

    def count(self, kind: str) -> int:
        return sum(1 for mode in self.opens if mode.startswith(kind))


def test_ten_thousand_marks_read_once_and_never_rewrite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = _store(tmp_path)
    store.mark("seed", "unit", ProgressStatus.OK)
    spy = _IoSpy(monkeypatch)

    for number in range(_MARKS):
        store.mark("collect-prs", f"repo-{number}", ProgressStatus.OK)
        assert store.status_of("collect-prs", f"repo-{number}") is ProgressStatus.OK

    assert spy.count("r") <= 1
    assert spy.count("a") == _MARKS
    assert spy.fsyncs == _MARKS
    assert spy.replaces == 0


def test_status_queries_after_the_first_load_do_no_io(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _store(tmp_path).mark("collect-prs", "a", ProgressStatus.OK)
    store = _store(tmp_path)
    store.status_of("collect-prs", "a")
    spy = _IoSpy(monkeypatch)

    for _ in range(1000):
        assert store.status_of("collect-prs", "a") is ProgressStatus.OK
        assert store.status_of("collect-prs", "missing") is None

    assert spy.opens == []


def test_last_line_of_a_unit_wins(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.mark("collect-prs", "a", ProgressStatus.FAILURE, "HTTP 502")
    store.mark("collect-prs", "a", ProgressStatus.OK)

    reopened = _store(tmp_path)

    assert reopened.status_of("collect-prs", "a") is ProgressStatus.OK
    assert len(_path(tmp_path).read_text(encoding="utf-8").splitlines()) == 3


def test_reader_sees_only_the_latest_line_of_each_unit(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.mark("collect-prs", "a", ProgressStatus.FAILURE, "x")
    store.mark("collect-prs", "a", ProgressStatus.OK)

    records = CsvStorageBackend(tmp_path).reader(PROGRESS_SCHEMA, "P1").read_all()

    assert [(r.unit, r.status) for r in records] == [("a", ProgressStatus.OK)]


def test_opening_compacts_repeated_lines_atomically(tmp_path: Path) -> None:
    store = _store(tmp_path)
    for number in range(5):
        store.mark("collect-prs", "a", ProgressStatus.FAILURE, f"try {number}")
    store.mark("collect-prs", "a", ProgressStatus.OK)
    store.mark("collect-prs", "b", ProgressStatus.OK)

    _store(tmp_path).mark("collect-prs", "c", ProgressStatus.OK)

    lines = _path(tmp_path).read_text(encoding="utf-8").splitlines()
    assert lines[0] == _HEADER.strip()
    assert [line.split(",")[1] for line in lines[1:]] == ["a", "b", "c"]
    assert list(_path(tmp_path).parent.glob(".*.tmp")) == []


def test_old_file_is_read_normally(tmp_path: Path) -> None:
    path = _path(tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text(
        _HEADER + "collect-prs,a,ok,2026-01-01T00:00:00Z,\n"
        "collect-prs,b,falha,2026-01-01T00:00:00Z,HTTP 502\n",
        encoding="utf-8",
    )

    store = _store(tmp_path)

    assert store.status_of("collect-prs", "a") is ProgressStatus.OK
    assert store.status_of("collect-prs", "b") is ProgressStatus.FAILURE
    store.mark("collect-prs", "c", ProgressStatus.OK)
    assert _store(tmp_path).status_of("collect-prs", "c") is ProgressStatus.OK


@pytest.mark.parametrize("cut", [1, 12, 30, 38])
def test_resume_ignores_only_the_incomplete_line(tmp_path: Path, cut: int) -> None:
    store = _store(tmp_path)
    store.mark("collect-prs", "a", ProgressStatus.OK)
    store.mark("collect-prs", "b", ProgressStatus.OK)
    path = _path(tmp_path)
    content = path.read_bytes()
    last_start = content.rstrip(b"\n").rfind(b"\n") + 1
    path.write_bytes(content[: last_start + cut])

    resumed = _store(tmp_path)

    assert resumed.status_of("collect-prs", "a") is ProgressStatus.OK
    assert resumed.status_of("collect-prs", "b") is None
    resumed.mark("collect-prs", "b", ProgressStatus.OK)
    assert _store(tmp_path).status_of("collect-prs", "b") is ProgressStatus.OK
    assert _store(tmp_path).status_of("collect-prs", "a") is ProgressStatus.OK


def test_threads_marking_through_the_synchronized_wrapper_lose_nothing(tmp_path: Path) -> None:
    shared = SynchronizedProgressStore(_store(tmp_path))
    per_thread = 50

    def work(index: int) -> None:
        for number in range(per_thread):
            shared.mark("collect-prs", f"{index}-{number}", ProgressStatus.OK)

    run_in_threads(8, work)

    reopened = _store(tmp_path)
    for index in range(8):
        for number in range(per_thread):
            assert reopened.status_of("collect-prs", f"{index}-{number}") is ProgressStatus.OK
