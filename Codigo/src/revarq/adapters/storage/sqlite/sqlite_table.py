"""Uma tabela por schema: DDL, leitura e gravação derivadas do ``Schema``, sem SQL por tipo."""

import hashlib
import sqlite3
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.sqlite.sql_column import sql_column
from revarq.adapters.storage.sqlite.sqlite_database import STORAGE_VERSION, SqliteDatabase
from revarq.domain.errors import ContractViolation

__all__ = ["SqliteTable"]

_MAX_REPORTED_KEYS = 5


class SqliteTable[R]:
    """Operações de uma tabela. Cada método abre sua própria transação no banco."""

    def __init__(self, database: SqliteDatabase, schema: Schema[R]) -> None:
        self._database = database
        self._schema = schema
        self._columns = tuple(sql_column(column) for column in schema.columns)
        self._by_name = {column.name: column for column in self._columns}
        self._table = f'"{schema.name}"'
        self._names = ", ".join(f'"{column.name}"' for column in self._columns)

    def read_all(self) -> list[R]:
        with self._database.reading() as connection:
            if connection is None or not self._database.has_table(connection, self._schema.name):
                return []
            self._ensure(connection)
            cells = [self._cells(row) for row in self._select(connection)]
        cells.sort(key=self._schema.key_of)
        return [self._schema.decode(row) for row in cells]

    def replace_matching(self, predicate: Callable[[R], bool], records: Iterable[R]) -> None:
        """Lê as linhas, aplica o predicado, apaga as que casam e insere, em uma transação."""
        new_rows = self._encode(records)
        with self._database.writing() as connection:
            self._ensure(connection)
            matched = self._matching_keys(connection, predicate)
            self._delete_keys(connection, matched)
            self._insert(connection, new_rows)

    def overwrite(self, records: Iterable[R]) -> None:
        new_rows = self._encode(records)
        with self._database.writing() as connection:
            self._ensure(connection)
            connection.execute(f"DELETE FROM {self._table}")
            self._insert(connection, new_rows)

    def upsert(self, records: Iterable[R]) -> None:
        """Insere ou substitui por chave natural; custo independente do tamanho da tabela."""
        new_rows = self._encode(records)
        with self._database.writing() as connection:
            self._ensure(connection)
            self._insert(connection, new_rows, or_replace=True)

    def encode(self, records: Iterable[R]) -> list[dict[str, str]]:
        """Células do contrato dos registros, prontas para ``replace_scope``."""
        return self._encode(records)

    def replace_scope(
        self,
        connection: sqlite3.Connection,
        scope: Mapping[str, str],
        rows: list[dict[str, str]],
    ) -> None:
        """Apaga as linhas do escopo (colunas iguais) e insere ``rows``, na transação aberta.

        O chamador abre e fecha a transação (``SqliteDatabase.writing``), então várias tabelas
        podem ser trocadas juntas. Custo independente do tamanho da tabela, se o escopo for
        um prefixo da chave (o índice único cobre).
        """
        self._ensure(connection)
        condition = " AND ".join(f'"{name}" = ?' for name in scope)
        values = [self._by_name[name].store(cell) for name, cell in scope.items()]
        connection.execute(f"DELETE FROM {self._table} WHERE {condition}", values)
        self._insert(connection, rows)

    def _ensure(self, connection: sqlite3.Connection) -> None:
        self._database.ensure_table(
            connection, self._schema.name, self._signature(), self._ddl(), self._rekey_ddl()
        )

    def _signature(self) -> str:
        parts = [str(STORAGE_VERSION), *(c.definition for c in self._columns), *self._schema.key]
        return hashlib.sha256("|".join(parts).encode()).hexdigest()

    def _ddl(self) -> tuple[str, ...]:
        columns = ", ".join(column.definition for column in self._columns)
        key = ", ".join(f'"{name}"' for name in self._schema.key)
        index = f'"{self._schema.name}__chave"'
        return (
            f"CREATE TABLE {self._table} ({columns})",
            f"CREATE UNIQUE INDEX {index} ON {self._table} ({key})",
        )

    def _rekey_ddl(self) -> tuple[str, ...]:
        """Refaz só o índice único, para quando a chave do contrato mudou e as colunas não."""
        index = f'"{self._schema.name}__chave"'
        return (f"DROP INDEX IF EXISTS {index}", self._ddl()[1])

    def _encode(self, records: Iterable[R]) -> list[dict[str, str]]:
        return [self._schema.encode(record) for record in records]

    def _select(self, connection: sqlite3.Connection) -> list[tuple[Any, ...]]:
        return connection.execute(f"SELECT {self._names} FROM {self._table}").fetchall()

    def _cells(self, row: tuple[Any, ...]) -> dict[str, str]:
        return {
            column.name: column.load(value)
            for column, value in zip(self._columns, row, strict=True)
        }

    def _matching_keys(
        self, connection: sqlite3.Connection, predicate: Callable[[R], bool]
    ) -> list[tuple[str, ...]]:
        matched: list[tuple[str, ...]] = []
        for row in self._select(connection):
            cells = self._cells(row)
            if predicate(self._schema.decode(cells)):
                matched.append(self._schema.key_of(cells))
        return matched

    def _delete_keys(self, connection: sqlite3.Connection, keys: list[tuple[str, ...]]) -> None:
        condition = " AND ".join(f'"{name}" = ?' for name in self._schema.key)
        connection.executemany(
            f"DELETE FROM {self._table} WHERE {condition}", [self._key_values(k) for k in keys]
        )

    def _key_values(self, key: tuple[str, ...]) -> list[object]:
        return [
            self._by_name[name].store(cell)
            for name, cell in zip(self._schema.key, key, strict=True)
        ]

    def _insert(
        self,
        connection: sqlite3.Connection,
        rows: list[dict[str, str]],
        *,
        or_replace: bool = False,
    ) -> None:
        verb = "INSERT OR REPLACE" if or_replace else "INSERT"
        marks = ", ".join("?" for _ in self._columns)
        statement = f"{verb} INTO {self._table} ({self._names}) VALUES ({marks})"
        try:
            connection.executemany(statement, [self._values(row) for row in rows])
        except sqlite3.IntegrityError as error:
            raise ContractViolation(self._integrity_message(rows)) from error
        except OverflowError as error:
            raise ContractViolation(f"{self._schema.name}: value out of range: {error}") from error

    def _values(self, row: dict[str, str]) -> list[object]:
        return [column.store(row[column.name]) for column in self._columns]

    def _integrity_message(self, rows: list[dict[str, str]]) -> str:
        seen: set[tuple[str, ...]] = set()
        duplicated: list[tuple[str, ...]] = []
        for row in rows:
            key = self._schema.key_of(row)
            if key in seen:
                duplicated.append(key)
            seen.add(key)
        if duplicated:
            return f"{self._schema.name}: duplicated keys {sorted(duplicated)[:_MAX_REPORTED_KEYS]}"
        return f"{self._schema.name}: duplicated keys or a required value is missing"
