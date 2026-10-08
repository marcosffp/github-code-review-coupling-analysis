"""Escritor CSV de acréscimo (journal): uma linha acrescentada por gravação, custo constante."""

import csv
import io
import os
from collections.abc import Iterable
from pathlib import Path

from revarq.adapters.storage.csv.atomic_file_writer import AtomicFileWriter
from revarq.adapters.storage.csv.csv_journal_reader import CsvJournalReader
from revarq.adapters.storage.csv.csv_record_writer import CsvRecordWriter
from revarq.adapters.storage.schema import Schema

__all__ = ["CsvJournalWriter"]


class CsvJournalWriter[R](CsvRecordWriter[R]):
    """Escritor de um arquivo de acréscimo, com ``append`` além das operações da porta.

    ``append`` abre o arquivo em modo de acréscimo, grava as linhas e faz ``fsync``: o custo
    não depende do tamanho do arquivo. Na primeira operação o arquivo é lido uma vez e,
    se tiver linhas repetidas ou um final incompleto, é compactado de forma atômica (assim
    a próxima linha nunca é colada num final incompleto). As operações ``replace_matching``
    e ``overwrite`` continuam valendo, reescrevendo o arquivo.

    Como o ``CsvRecordWriter``, assume um único escritor por arquivo e não é seguro para
    várias threads; ``SynchronizedRecordWriter`` o protege.
    """

    def __init__(self, path: Path, schema: Schema[R], file_writer: AtomicFileWriter) -> None:
        self._journal = CsvJournalReader(path, schema)
        super().__init__(path, schema, file_writer, self._journal)
        self._opened = False
        self._dirty = False

    def append(self, records: Iterable[R]) -> None:
        """Acrescenta ``records`` ao fim do arquivo; para a mesma chave, a última linha vale."""
        rows = [self._schema.encode(record) for record in records]
        self._open()
        try:
            self._write(rows)
        except BaseException:
            # Pode ter ficado uma linha pela metade: a próxima operação lê e compacta de novo.
            self._opened = False
            self._dirty = True
            self._records = None
            raise
        self._records = None
        self._dirty = True

    def _write(self, rows: list[dict[str, str]]) -> None:
        if not self._has_content():
            self._file_writer.write_text(self._path, self._render([]))
        with self._path.open("a", encoding="utf-8", newline="") as handle:
            handle.write(self._lines(rows))
            handle.flush()
            os.fsync(handle.fileno())

    def compact(self) -> None:
        """Reescreve o arquivo ordenado pela chave, sem linhas repetidas, se houve ``append``.

        Chamado ao fim da execução para que o arquivo não dependa da ordem em que as threads
        terminaram (o conteúdo é o mesmo com qualquer ``--jobs``).
        """
        if not self._dirty:
            return
        self._store(self._journal.scan().records)
        self._dirty = False

    def overwrite(self, records: Iterable[R]) -> None:
        super().overwrite(records)
        self._opened = True

    def _loaded_records(self) -> list[R]:
        self._open()
        return super()._loaded_records()

    def _open(self) -> None:
        if self._opened:
            return
        scan = self._journal.scan()
        if scan.needs_compaction:
            self._store(scan.records)
        self._opened = True

    def _has_content(self) -> bool:
        try:
            return self._path.stat().st_size > 0
        except FileNotFoundError:
            return False

    def _lines(self, rows: list[dict[str, str]]) -> str:
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=self._schema.header, lineterminator="\n")
        writer.writerows(rows)
        return buffer.getvalue()
