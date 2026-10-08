"""Adapter CSV de leitura para qualquer schema do contrato."""

import csv
from pathlib import Path

from revarq.adapters.storage.schema import Schema
from revarq.domain.errors import ContractViolation

__all__ = ["CsvRecordReader"]

_FIRST_DATA_LINE = 2
_MAX_CELL_SIZE = 2**30

# O limite padrão do módulo ``csv`` (128 KB por célula) rejeitaria o texto de comentários longos.
csv.field_size_limit(_MAX_CELL_SIZE)


class CsvRecordReader[R]:
    def __init__(self, path: Path, schema: Schema[R]) -> None:
        self._path = path
        self._schema = schema

    def read_all(self) -> list[R]:
        return [self._schema.decode(row) for row in self._read_rows()]

    def _read_rows(self) -> list[dict[str, str]]:
        lines = self._read_lines()
        if not lines:
            return []
        header, *body = lines
        self._require_expected_header(header)
        return [
            self._to_row(line_number, cells)
            for line_number, cells in enumerate(body, start=_FIRST_DATA_LINE)
        ]

    def _read_lines(self) -> list[list[str]]:
        try:
            with self._path.open(encoding="utf-8-sig", newline="") as handle:
                return list(csv.reader(handle))
        except FileNotFoundError:
            return []

    def _require_expected_header(self, header: list[str]) -> None:
        if tuple(header) != self._schema.header:
            raise ContractViolation(
                f"{self._path.name}: unexpected header {header}, "
                f"expected {list(self._schema.header)}"
            )

    def _to_row(self, line_number: int, cells: list[str]) -> dict[str, str]:
        expected = len(self._schema.header)
        if len(cells) != expected:
            raise ContractViolation(
                f"{self._path.name}:{line_number}: expected {expected} cells, got {len(cells)}"
            )
        return dict(zip(self._schema.header, cells, strict=True))
