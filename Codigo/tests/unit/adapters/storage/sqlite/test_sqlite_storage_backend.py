"""Comportamentos próprios do adaptador SQLite (o contrato comum está em ``..``)."""

import sqlite3
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.adapters.storage.codecs.shared import TEXT
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schemas.progress import PROGRESS_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.schemas.releases import RELEASES_SCHEMA
from revarq.adapters.storage.sqlite.sqlite_database import SqliteDatabase
from revarq.adapters.storage.sqlite.sqlite_storage_backend import SqliteStorageBackend
from revarq.adapters.synchronized import SynchronizedRecordWriter
from revarq.domain.errors import ContractViolation
from revarq.domain.models.progress_status import ProgressStatus
from tests.fakes.contract_builders import pull_request_record, release
from tests.fakes.fake_clock import FakeClock
from tests.fakes.threads import run_in_threads

_NOW = datetime(2026, 2, 1, tzinfo=UTC)


def _file(root: Path, suffix: str = "P1") -> Path:
    return SqliteStorageBackend(root).path_for(suffix)


def test_one_database_file_per_suffix_inside_the_data_dir(tmp_path: Path) -> None:
    backend = SqliteStorageBackend(tmp_path)

    backend.writer(RELEASES_SCHEMA, "P1").overwrite([release(0)])
    backend.writer(RELEASES_SCHEMA, "P2").overwrite([release(0)])

    assert sorted(path.name for path in tmp_path.glob("*.sqlite")) == [
        "revarq_P1.sqlite",
        "revarq_P2.sqlite",
    ]


def test_reading_does_not_create_the_file(tmp_path: Path) -> None:
    assert SqliteStorageBackend(tmp_path).reader(RELEASES_SCHEMA, "P1").read_all() == []

    assert list(tmp_path.iterdir()) == []


def test_values_are_stored_with_sql_types(tmp_path: Path) -> None:
    record = pull_request_record(
        3, touched_modules=("a", "b"), touched_module_count=2, in_delta_sample=True
    )
    SqliteStorageBackend(tmp_path).writer(PULL_REQUESTS_SCHEMA, "P1").overwrite([record])

    with sqlite3.connect(_file(tmp_path)) as raw:
        row = raw.execute(
            "SELECT pr_id, amostra_delta, modulos_tocados, tempo_merge_h, created_at, "
            "typeof(pr_id), typeof(amostra_delta), typeof(tempo_merge_h) FROM pr_dados"
        ).fetchone()

    assert row == (3, 1, '["a", "b"]', 24.0, "2024-01-02T00:00:00Z", "integer", "integer", "real")


def test_missing_optional_value_is_null(tmp_path: Path) -> None:
    backend = SqliteStorageBackend(tmp_path)
    store = RecordProgressStore(
        backend.reader(PROGRESS_SCHEMA, "P1"),
        backend.writer(PROGRESS_SCHEMA, "P1"),
        FakeClock(_NOW),
    )

    store.mark("collect-prs", "repo", ProgressStatus.OK)

    with sqlite3.connect(_file(tmp_path)) as raw:
        assert raw.execute("SELECT motivo FROM progresso").fetchone() == (None,)


def test_journal_mode_is_wal_and_foreign_keys_are_on(tmp_path: Path) -> None:
    database = SqliteDatabase(tmp_path / "x.sqlite")
    with database.writing() as connection:
        mode = connection.execute("PRAGMA journal_mode").fetchone()[0]
        foreign_keys = connection.execute("PRAGMA foreign_keys").fetchone()[0]
    database.close()

    assert (mode, foreign_keys) == ("wal", 1)


def test_the_natural_key_is_a_unique_index(tmp_path: Path) -> None:
    SqliteStorageBackend(tmp_path).writer(RELEASES_SCHEMA, "P1").overwrite([release(0)])

    with sqlite3.connect(_file(tmp_path)) as raw:
        indexes = raw.execute("PRAGMA index_list('releases')").fetchall()

    assert [index[2] for index in indexes] == [1]


def test_a_failing_predicate_leaves_the_table_untouched(tmp_path: Path) -> None:
    backend = SqliteStorageBackend(tmp_path)
    writer = backend.writer(RELEASES_SCHEMA, "P1")
    writer.overwrite([release(0, "a/a"), release(0, "b/b")])
    seen: list[str] = []

    def boom(record: object) -> bool:
        seen.append("x")
        if len(seen) == 2:
            raise RuntimeError("boom")
        return True

    with pytest.raises(RuntimeError):
        writer.replace_matching(boom, [release(1, "c/c")])

    read = backend.reader(RELEASES_SCHEMA, "P1").read_all()
    assert [r.repo_id.value for r in read] == ["a__a", "b__b"]
    writer.overwrite([release(0, "z/z")])
    assert [r.repo_id.value for r in backend.reader(RELEASES_SCHEMA, "P1").read_all()] == ["z__z"]


def test_upsert_inserts_and_replaces_by_the_natural_key(tmp_path: Path) -> None:
    backend = SqliteStorageBackend(tmp_path)
    writer = backend.writer(RELEASES_SCHEMA, "P1")
    writer.overwrite([release(0, "a/a"), release(0, "b/b")])

    writer.upsert([release(0, "a/a", commit_char="c"), release(1, "a/a")])  # type: ignore[attr-defined]

    read = backend.reader(RELEASES_SCHEMA, "P1").read_all()
    assert [(r.repo_id.value, r.release_index.position, r.commit_sha.value[0]) for r in read] == [
        ("a__a", 0, "c"),
        ("a__a", 1, "b"),
        ("b__b", 0, "a"),
    ]


def test_eight_threads_through_one_wrapper_lose_nothing(tmp_path: Path) -> None:
    backend = SqliteStorageBackend(tmp_path)
    writer = SynchronizedRecordWriter(backend.writer(RELEASES_SCHEMA, "P1"))
    per_thread = 20

    def work(index: int) -> None:
        name = f"o/r{index}"
        for position in range(per_thread):
            writer.upsert([release(position, name)])
        writer.replace_matching(lambda r: r.repo_id.value == f"o__r{index}", [release(0, name)])

    run_in_threads(8, work)

    read = backend.reader(RELEASES_SCHEMA, "P1").read_all()
    assert sorted(r.repo_id.value for r in read) == sorted(f"o__r{i}" for i in range(8))


def test_reopening_after_close_keeps_the_data(tmp_path: Path) -> None:
    backend = SqliteStorageBackend(tmp_path)
    backend.writer(RELEASES_SCHEMA, "P1").overwrite([release(0)])
    backend.close()

    assert backend.reader(RELEASES_SCHEMA, "P1").read_all() == [release(0)]
    assert SqliteStorageBackend(tmp_path).reader(RELEASES_SCHEMA, "P1").read_all() == [release(0)]


def test_a_changed_schema_is_refused_with_a_clear_error(tmp_path: Path) -> None:
    SqliteStorageBackend(tmp_path).writer(RELEASES_SCHEMA, "P1").overwrite([release(0)])
    changed = replace(
        RELEASES_SCHEMA, columns=(*RELEASES_SCHEMA.columns, Column("extra", "tag", TEXT))
    )

    with pytest.raises(ContractViolation, match="different schema"):
        SqliteStorageBackend(tmp_path).reader(changed, "P1").read_all()


def test_a_different_storage_version_is_refused(tmp_path: Path) -> None:
    SqliteStorageBackend(tmp_path).writer(RELEASES_SCHEMA, "P1").overwrite([release(0)])
    with sqlite3.connect(_file(tmp_path)) as raw:
        raw.execute("PRAGMA user_version=99")

    with pytest.raises(ContractViolation, match="storage version 99"):
        SqliteStorageBackend(tmp_path).reader(RELEASES_SCHEMA, "P1").read_all()


def test_progress_marks_use_upsert_and_survive_reopening(tmp_path: Path) -> None:
    def store() -> RecordProgressStore:
        backend = SqliteStorageBackend(tmp_path)
        return RecordProgressStore(
            backend.reader(PROGRESS_SCHEMA, "P1"),
            backend.writer(PROGRESS_SCHEMA, "P1"),
            FakeClock(_NOW),
        )

    first = store()
    first.mark("collect-prs", "a", ProgressStatus.FAILURE, "x")
    first.mark("collect-prs", "a", ProgressStatus.OK)

    assert store().status_of("collect-prs", "a") is ProgressStatus.OK
    with sqlite3.connect(_file(tmp_path)) as raw:
        assert raw.execute("SELECT count(*) FROM progresso").fetchone() == (1,)
