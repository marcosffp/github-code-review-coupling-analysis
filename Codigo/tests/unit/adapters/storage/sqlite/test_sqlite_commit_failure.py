"""Falha no ``COMMIT`` ou no ``ROLLBACK``: a transação é desfeita e a conexão volta a servir."""

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from revarq.adapters.storage.schemas.releases import RELEASES_SCHEMA
from revarq.adapters.storage.sqlite.sqlite_database import SqliteDatabase
from revarq.adapters.storage.sqlite.sqlite_record_writer import SqliteRecordWriter
from revarq.adapters.storage.sqlite.sqlite_table import SqliteTable
from tests.fakes.contract_builders import release


class _Flaky:
    """Proxy da conexão (uma ``sqlite3.Connection`` real não aceita troca de métodos)."""

    def __init__(self, inner: sqlite3.Connection, *, fail_rollback: bool = False) -> None:
        self._inner = inner
        self._fail_rollback = fail_rollback
        self.commit_failed = False

    @property
    def in_transaction(self) -> bool:
        return self._inner.in_transaction

    def execute(self, sql: str, *args: Any) -> sqlite3.Cursor:
        if sql == "COMMIT" and not self.commit_failed:
            self.commit_failed = True
            raise sqlite3.OperationalError("disk I/O error")
        if sql == "ROLLBACK" and self._fail_rollback:
            raise sqlite3.OperationalError("rollback failed")
        return self._inner.execute(sql, *args)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


def _setup(tmp_path: Path) -> tuple[SqliteDatabase, SqliteRecordWriter[Any], SqliteTable[Any]]:
    database = SqliteDatabase(tmp_path / "x.sqlite")
    table = SqliteTable(database, RELEASES_SCHEMA)
    writer = SqliteRecordWriter(table)
    writer.overwrite([release(0, "a/a")])
    return database, writer, table


def _names(table: SqliteTable[Any]) -> list[str]:
    return [record.repo_id.value for record in table.read_all()]


def test_a_failed_commit_rolls_back_and_the_connection_is_usable_again(tmp_path: Path) -> None:
    database, writer, table = _setup(tmp_path)
    flaky = _Flaky(database._connection)  # type: ignore[arg-type]
    database._connection = flaky  # type: ignore[assignment]

    with pytest.raises(sqlite3.OperationalError, match="disk I/O"):
        writer.overwrite([release(0, "z/z")])
    writer.overwrite([release(0, "b/b")])

    assert flaky.commit_failed
    assert _names(table) == ["b__b"]


def test_a_failing_rollback_does_not_mask_the_original_error(tmp_path: Path) -> None:
    database, writer, table = _setup(tmp_path)
    flaky = _Flaky(database._connection, fail_rollback=True)  # type: ignore[arg-type]
    database._connection = flaky  # type: ignore[assignment]

    with pytest.raises(sqlite3.OperationalError, match="disk I/O"):
        writer.overwrite([release(0, "z/z")])

    assert _names(table) == ["a__a"]
    writer.overwrite([release(0, "c/c")])
    assert _names(table) == ["c__c"]
