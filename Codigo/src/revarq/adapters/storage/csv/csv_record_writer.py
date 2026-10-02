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


class CsvRecordWriter[R]:
    """Assume um único escritor por arquivo (sem lock: read-modify-write concorrente perde
    atualizações). As linhas são ordenadas pela chave codificada (ordem textual)."""

    def __init__(self, path: Path, schema: Schema[R], file_writer: AtomicFileWriter) -> None:
        self._path = path
        self._schema = schema
        self._file_writer = file_writer
        self._reader = CsvRecordReader(path, schema)

    def replace_matching(self, predicate: Callable[[R], bool], records: Iterable[R]) -> None:
        kept = [record for record in self._reader.read_all() if not predicate(record)]
        self._store([*kept, *records])

    def overwrite(self, records: Iterable[R]) -> None:
        self._store(list(records))

    def _store(self, records: list[R]) -> None:
        rows = [self._schema.encode(record) for record in records]
        self._require_unique_keys(rows)
        rows.sort(key=self._schema.key_of)
        self._file_writer.write_text(self._path, self._render(rows))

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
