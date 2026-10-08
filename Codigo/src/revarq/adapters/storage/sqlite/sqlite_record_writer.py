"""Escritor SQLite de qualquer schema do contrato: cada operação é uma transação."""

from collections.abc import Callable, Iterable

from revarq.adapters.storage.sqlite.sqlite_table import SqliteTable

__all__ = ["SqliteRecordWriter"]


class SqliteRecordWriter[R]:
    """Implementa ``RecordWriter`` e as extensões ``replace_matching_many`` e ``upsert``.

    Seguro para várias threads por causa da trava do ``SqliteDatabase``; mesmo assim o
    ``Container`` envolve o escritor em ``SynchronizedRecordWriter`` (um por objeto), como nos
    outros adapters. Todo schema declara chave, então ``upsert`` sempre existe.
    """

    def __init__(self, table: SqliteTable[R]) -> None:
        self._table = table

    def replace_matching(self, predicate: Callable[[R], bool], records: Iterable[R]) -> None:
        self._table.replace_matching(predicate, records)

    def replace_matching_many(self, predicate: Callable[[R], bool], records: Iterable[R]) -> None:
        """Substitui várias unidades de uma vez, em uma transação."""
        self._table.replace_matching(predicate, records)

    def overwrite(self, records: Iterable[R]) -> None:
        self._table.overwrite(records)

    def upsert(self, records: Iterable[R]) -> None:
        """Insere ou substitui por chave natural, atomicamente."""
        self._table.upsert(records)
