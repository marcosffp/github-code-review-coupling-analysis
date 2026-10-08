"""Adapter CSV de escrita, atômico e idempotente, para qualquer schema."""

import csv
import io
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path

from revarq.adapters.storage.csv.atomic_file_writer import AtomicFileWriter
from revarq.adapters.storage.csv.csv_record_reader import CsvRecordReader
from revarq.adapters.storage.schema import Schema
from revarq.domain.errors import ContractViolation

__all__ = ["CsvRecordWriter"]

_MAX_REPORTED_KEYS = 5
_MAX_CACHED_BYTES = 64 * 1024 * 1024


class CsvRecordWriter[R]:
    """Assume um único escritor por arquivo e não é seguro para várias threads: o
    read-modify-write concorrente perderia atualizações. Quem divide o escritor entre threads
    o envolve em ``SynchronizedRecordWriter`` (o ``Container`` faz isso). As linhas são
    ordenadas pela chave codificada (ordem textual)."""

    def __init__(
        self,
        path: Path,
        schema: Schema[R],
        file_writer: AtomicFileWriter,
        reader: CsvRecordReader[R] | None = None,
    ) -> None:
        self._path = path
        self._schema = schema
        self._file_writer = file_writer
        self._reader = reader if reader is not None else CsvRecordReader(path, schema)
        self._records: list[R] | None = None

    def replace_matching(self, predicate: Callable[[R], bool], records: Iterable[R]) -> None:
        current = self._loaded_records()
        kept = [record for record in current if not predicate(record)]
        self._store([*kept, *records])

    def replace_matching_many(self, predicate: Callable[[R], bool], records: Iterable[R]) -> None:
        """Substitui várias unidades com uma única leitura e escrita atômica."""
        current = self._loaded_records()
        kept = [record for record in current if not predicate(record)]
        self._store([*kept, *records])

    def overwrite(self, records: Iterable[R]) -> None:
        self._store(list(records))

    def _loaded_records(self) -> list[R]:
        if self._records is None:
            records = self._reader.read_all()
            if self._cache_allowed():
                self._records = records
            return records
        return self._records

    def _store(self, records: list[R]) -> None:
        rows = [self._schema.encode(record) for record in records]
        self._require_unique_keys(rows)
        rows.sort(key=self._schema.key_of)
        self._file_writer.write_text(self._path, self._render(rows))
        self._records = list(records) if self._cache_allowed() else None

    def _cache_allowed(self) -> bool:
        try:
            return self._path.stat().st_size <= _MAX_CACHED_BYTES
        except OSError:
            return False

    def _require_unique_keys(self, rows: list[dict[str, str]]) -> None:
        counts = Counter(self._schema.key_of(row) for row in rows)
        duplicated = sorted(key for key, count in counts.items() if count > 1)
        if duplicated:
            raise ContractViolation(
                f"{self._path.name}: duplicated keys {duplicated[:_MAX_REPORTED_KEYS]}"
            )

    def _render(self, rows: list[dict[str, str]]) -> str:
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=self._schema.header, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        return buffer.getvalue()
