"""Backend CSV: ``<data_dir>/<pasta>/<schema>_<sufixo>.csv``."""

import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from revarq.adapters.storage.csv.atomic_file_writer import AtomicFileWriter
from revarq.adapters.storage.csv.csv_journal_reader import CsvJournalReader
from revarq.adapters.storage.csv.csv_journal_writer import CsvJournalWriter
from revarq.adapters.storage.csv.csv_record_reader import CsvRecordReader
from revarq.adapters.storage.csv.csv_record_writer import CsvRecordWriter
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.unit_write import UnitWrite
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["CsvStorageBackend"]


class CsvStorageBackend:
    def __init__(self, data_dir: Path) -> None:
        self._data_dir = data_dir
        self._file_writer = AtomicFileWriter()
        self._unit_lock = threading.Lock()
        self._unit_writers: dict[Path, CsvRecordWriter[Any]] = {}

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

    def write_unit(self, suffix: str, writes: Sequence[UnitWrite[Any]]) -> None:
        """Uma gravação atômica por arquivo, na ordem dada (veja ``StorageBackend``).

        Sem transação entre arquivos: se uma gravação falha, as anteriores ficam. Os escritores
        das unidades são guardados (um por arquivo) para reaproveitar o cache de leitura, e as
        unidades são serializadas por uma trava, porque o ``CsvRecordWriter`` não é seguro
        para threads.
        """
        with self._unit_lock:
            for write in writes:
                writer = self._unit_writer(write.schema, suffix)
                writer.replace_matching(write.matches, write.records)

    def path_for(self, schema: Schema[Any], suffix: str) -> Path:
        return self._data_dir / schema.folder / f"{schema.name}_{suffix}.csv"

    def _unit_writer(self, schema: Schema[Any], suffix: str) -> CsvRecordWriter[Any]:
        path = self.path_for(schema, suffix)
        if path not in self._unit_writers:
            self._unit_writers[path] = CsvRecordWriter(path, schema, self._file_writer)
        return self._unit_writers[path]
