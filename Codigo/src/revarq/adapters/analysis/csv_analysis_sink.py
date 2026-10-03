"""Saída das análises: tabelas CSV simples e caminhos dos gráficos."""

import csv
import io
import math
from collections.abc import Iterable, Sequence
from pathlib import Path

from revarq.adapters.storage.csv.atomic_file_writer import AtomicFileWriter
from revarq.domain.errors import ContractViolation
from revarq.ports.analysis_sink import Cell, require_slug

__all__ = ["CsvAnalysisSink"]

_SIGNIFICANT_DIGITS = 6


class CsvAnalysisSink:
    """Grava ``<tables_dir>/<nome>.csv`` e entrega ``<charts_dir>/<nome>.png``.

    CSV em UTF-8 com ``\\n``, vazio para ``None`` e floats com 6 dígitos significativos.
    """

    def __init__(self, tables_dir: Path, charts_dir: Path) -> None:
        self._tables_dir = tables_dir
        self._charts_dir = charts_dir
        self._writer = AtomicFileWriter()

    def table(self, name: str, header: Sequence[str], rows: Iterable[Sequence[Cell]]) -> None:
        require_slug(name)
        content = _render(header, rows)
        self._writer.write_text(self._tables_dir / f"{name}.csv", content)

    def chart_path(self, name: str) -> Path:
        require_slug(name)
        return self._charts_dir / f"{name}.png"


def _render(header: Sequence[str], rows: Iterable[Sequence[Cell]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    for row in rows:
        if len(row) != len(header):
            raise ContractViolation(f"row has {len(row)} cells, header has {len(header)}")
        writer.writerow(_format_cell(cell) for cell in row)
    return buffer.getvalue()


def _format_cell(cell: Cell) -> str:
    if cell is None:
        return ""
    if isinstance(cell, float):
        return _format_float(cell)
    return str(cell)


def _format_float(value: float) -> str:
    if not math.isfinite(value):
        raise ContractViolation(f"table cell must be finite, got {value}")
    return format(value + 0.0, f".{_SIGNIFICANT_DIGITS}g")
