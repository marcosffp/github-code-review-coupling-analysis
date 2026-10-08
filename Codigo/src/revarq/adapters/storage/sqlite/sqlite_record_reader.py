"""Leitor SQLite de qualquer schema do contrato."""

from revarq.adapters.storage.sqlite.sqlite_table import SqliteTable

__all__ = ["SqliteRecordReader"]


class SqliteRecordReader[R]:
    def __init__(self, table: SqliteTable[R]) -> None:
        self._table = table

    def read_all(self) -> list[R]:
        return self._table.read_all()
