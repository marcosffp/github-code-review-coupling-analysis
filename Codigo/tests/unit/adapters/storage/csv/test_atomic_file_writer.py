import os
import stat
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from revarq.adapters.storage.csv.atomic_file_writer import AtomicFileWriter
from tests.fakes.threads import run_in_threads


def test_writes_content_creating_parent_directories(tmp_path: Path) -> None:
    target = tmp_path / "dados" / "repos_P1.csv"

    AtomicFileWriter().write_text(target, "a,b\n")

    assert target.read_text(encoding="utf-8") == "a,b\n"


def test_leaves_no_temporary_files(tmp_path: Path) -> None:
    AtomicFileWriter().write_text(tmp_path / "x.csv", "1\n")

    assert [path.name for path in tmp_path.iterdir()] == ["x.csv"]


def test_failure_keeps_previous_content_and_cleans_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "x.csv"
    target.write_text("old\n", encoding="utf-8")

    def _failing_replace(source: str, destination: Path) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", _failing_replace)

    with pytest.raises(OSError, match="disk full"):
        AtomicFileWriter().write_text(target, "new\n")

    assert target.read_text(encoding="utf-8") == "old\n"
    assert [path.name for path in tmp_path.iterdir()] == ["x.csv"]


def test_new_file_gets_default_mode(tmp_path: Path) -> None:
    target = tmp_path / "x.csv"

    AtomicFileWriter().write_text(target, "1\n")

    assert stat.S_IMODE(target.stat().st_mode) == 0o644


def test_existing_target_keeps_its_mode(tmp_path: Path) -> None:
    target = tmp_path / "x.csv"
    target.write_text("old\n", encoding="utf-8")
    target.chmod(0o600)

    AtomicFileWriter().write_text(target, "new\n")

    assert stat.S_IMODE(target.stat().st_mode) == 0o600


def test_content_is_fsynced_before_replace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []
    real_fsync = os.fsync

    def _recording_fsync(descriptor: int) -> None:
        calls.append(descriptor)
        real_fsync(descriptor)

    monkeypatch.setattr(os, "fsync", _recording_fsync)

    AtomicFileWriter().write_text(tmp_path / "x.csv", "1\n")

    assert len(calls) == 1


def test_concurrent_writes_to_the_same_destination_use_distinct_temporary_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "shared.json"
    temporaries: list[Path] = []
    # as duas threads só passam do replace se ambas já tiverem criado o temporário
    both_written = threading.Barrier(2, timeout=5)
    real_replace = os.replace

    def _meeting_replace(source: Path, destination: Path) -> None:
        temporaries.append(Path(source))
        both_written.wait()
        real_replace(source, destination)

    monkeypatch.setattr(os, "replace", _meeting_replace)
    contents = {0: "from-zero\n", 1: "from-one\n"}

    run_in_threads(2, lambda index: AtomicFileWriter().write_text(target, contents[index]))

    assert len(set(temporaries)) == 2
    assert target.read_text(encoding="utf-8") in contents.values()
    assert sorted(tmp_path.iterdir()) == [target]


def test_write_chunks_joins_the_chunks_in_order(tmp_path: Path) -> None:
    target = tmp_path / "x.csv"

    AtomicFileWriter().write_chunks(target, iter(["a,b\n", "1,2\n", "3,4\n"]))

    assert target.read_text(encoding="utf-8") == "a,b\n1,2\n3,4\n"


def test_write_chunks_keeps_the_previous_content_when_the_chunks_fail(tmp_path: Path) -> None:
    target = tmp_path / "x.csv"
    target.write_text("old\n", encoding="utf-8")

    def chunks() -> Iterator[str]:
        yield "new\n"
        raise ValueError("boom")

    with pytest.raises(ValueError, match="boom"):
        AtomicFileWriter().write_chunks(target, chunks())

    assert target.read_text(encoding="utf-8") == "old\n"
    assert [path.name for path in tmp_path.iterdir()] == ["x.csv"]
