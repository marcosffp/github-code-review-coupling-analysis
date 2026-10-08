"""Backend SQLite: um arquivo ``revarq_<sufixo>.sqlite`` por sufixo, uma tabela por schema."""

import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.sqlite.sqlite_database import SqliteDatabase
from revarq.adapters.storage.sqlite.sqlite_record_reader import SqliteRecordReader
from revarq.adapters.storage.sqlite.sqlite_record_writer import SqliteRecordWriter
from revarq.adapters.storage.sqlite.sqlite_table import SqliteTable
from revarq.adapters.storage.unit_write import UnitWrite
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["SqliteStorageBackend"]


class SqliteStorageBackend:
    """O ``suffix`` (``P1`` a ``P6``, ``consolidado``, ``final``) escolhe o arquivo, então há um
    arquivo ``.sqlite`` por integrante. Leitores e escritores do mesmo arquivo dividem a mesma
    conexão, criada sob demanda; ``close`` as fecha."""

    def __init__(self, data_dir: Path) -> None:
        self._data_dir = data_dir
        self._lock = threading.Lock()
        self._databases: dict[Path, SqliteDatabase] = {}

    def reader[R](self, schema: Schema[R], suffix: str) -> RecordReader[R]:
        return SqliteRecordReader(self._table(schema, suffix))

    def writer[R](self, schema: Schema[R], suffix: str) -> RecordWriter[R]:
        return SqliteRecordWriter(self._table(schema, suffix))

    def write_unit(self, suffix: str, writes: Sequence[UnitWrite[Any]]) -> None:
        """Todas as gravações numa só transação: ou aparecem todas, ou nenhuma.

        As linhas são codificadas antes de abrir a transação, então um registro inválido nem
        chega ao banco. Uma falha dentro da transação (por exemplo chave repetida) desfaz tudo.
        """
        database = self._database(self.path_for(suffix))
        tables = [SqliteTable(database, write.schema) for write in writes]
        encoded = [
            (table, write.scope_cells(), table.encode(write.records))
            for table, write in zip(tables, writes, strict=True)
        ]
        with database.writing() as connection:
            for table, scope, rows in encoded:
                table.replace_scope(connection, scope, rows)

    def path_for(self, suffix: str) -> Path:
        return self._data_dir / f"revarq_{suffix}.sqlite"

    def close(self) -> None:
        with self._lock:
            databases = list(self._databases.values())
            self._databases.clear()
        for database in databases:
            database.close()

    def _table[R](self, schema: Schema[R], suffix: str) -> SqliteTable[R]:
        return SqliteTable(self._database(self.path_for(suffix)), schema)

    def _database(self, path: Path) -> SqliteDatabase:
        with self._lock:
            database = self._databases.get(path)
            if database is None:
                database = self._databases[path] = SqliteDatabase(path)
            return database
