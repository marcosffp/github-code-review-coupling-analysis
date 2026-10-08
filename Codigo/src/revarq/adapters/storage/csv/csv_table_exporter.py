"""Exporta uma tabela do armazenamento como um arquivo CSV canônico."""

import csv
import io
from collections.abc import Iterable, Iterator, Sequence
from itertools import batched, pairwise
from pathlib import Path

from revarq.adapters.storage.csv.atomic_file_writer import AtomicFileWriter
from revarq.adapters.storage.schema import Schema
from revarq.domain.errors import ContractViolation
from revarq.ports.storage import RecordReader

__all__ = ["CsvTableExporter"]

_BATCH_ROWS = 500
_MAX_REPORTED_KEYS = 5


class CsvTableExporter[R]:
    """Lê a tabela pelo leitor e grava ``path`` com o mesmo formato do adaptador CSV.

    O arquivo sai ordenado pela chave codificada (ordem textual), em UTF-8, com ``\\n`` e com
    aspas só onde o CSV exige, então é idêntico byte a byte qualquer que seja o armazenamento de
    origem. Memória: os registros lidos ficam uma vez só; as linhas são codificadas e escritas
    em lotes de ``_BATCH_ROWS``, sem montar o arquivo inteiro como texto, e só a ordem (chaves e
    posições) é guardada à parte. Se ``required`` for falso e a tabela estiver vazia, nada é
    gravado.
    """

    def __init__(
        self,
        reader: RecordReader[R],
        schema: Schema[R],
        path: Path,
        file_writer: AtomicFileWriter,
        *,
        required: bool,
    ) -> None:
        self._reader = reader
        self._schema = schema
        self._path = path
        self._file_writer = file_writer
        self._required = required
        columns = {column.name: column for column in schema.columns}
        self._key_columns = tuple(columns[name] for name in schema.key)

    def export(self) -> int | None:
        """Grava o arquivo e devolve o número de linhas; ``None`` se não havia o que exportar."""
        records = self._reader.read_all()
        if not records and not self._required:
            return None
        order = self._ordered_positions(records)
        self._file_writer.write_chunks(self._path, self._chunks(records, order))
        return len(records)

    def _ordered_positions(self, records: Sequence[R]) -> list[int]:
        keys = [self._key_of(record) for record in records]
        order = sorted(range(len(records)), key=keys.__getitem__)
        self._require_unique(keys, order)
        return order

    def _key_of(self, record: R) -> tuple[str, ...]:
        return tuple(column.encode_from(record) for column in self._key_columns)

    def _require_unique(self, keys: Sequence[tuple[str, ...]], order: Sequence[int]) -> None:
        duplicated = sorted({keys[a] for a, b in pairwise(order) if keys[a] == keys[b]})
        if duplicated:
            raise ContractViolation(
                f"{self._path.name}: duplicated keys {duplicated[:_MAX_REPORTED_KEYS]}"
            )

    def _chunks(self, records: Sequence[R], order: Sequence[int]) -> Iterator[str]:
        yield _render([self._schema.header])
        for batch in batched(order, _BATCH_ROWS):
            yield _render(self._row_of(records[position]) for position in batch)

    def _row_of(self, record: R) -> list[str]:
        return list(self._schema.encode(record).values())


def _render(rows: Iterable[Sequence[str]]) -> str:
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\n").writerows(rows)
    return buffer.getvalue()
