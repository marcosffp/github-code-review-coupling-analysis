"""Backend CSV: ``<data_dir>/<pasta>/<schema>_<sufixo>.csv``."""

from pathlib import Path
from typing import Any

from revarq.adapters.storage.csv.atomic_file_writer import AtomicFileWriter
from revarq.adapters.storage.csv.csv_journal_reader import CsvJournalReader
from revarq.adapters.storage.csv.csv_journal_writer import CsvJournalWriter
from revarq.adapters.storage.csv.csv_record_reader import CsvRecordReader
from revarq.adapters.storage.csv.csv_record_writer import CsvRecordWriter
from revarq.adapters.storage.schema import Schema
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["CsvStorageBackend"]


class CsvStorageBackend:
    def __init__(self, data_dir: Path) -> None:
        self._data_dir = data_dir
        self._file_writer = AtomicFileWriter()

    def reader[R](self, schema: Schema[R], suffix: str) -> RecordReader[R]:
        path = self.path_for(schema, suffix)
        if schema.journal:
            return CsvJournalReader(path, schema)
        return CsvRecordReader(path, schema)

    def writer[R](self, schema: Schema[R], suffix: str) -> RecordWriter[R]:
        path = self.path_for(schema, suffix)
        if schema.journal:
            return CsvJournalWriter(path, schema, self._file_writer)
        return CsvRecordWriter(path, schema, self._file_writer)

    def path_for(self, schema: Schema[Any], suffix: str) -> Path:
        return self._data_dir / schema.folder / f"{schema.name}_{suffix}.csv"
