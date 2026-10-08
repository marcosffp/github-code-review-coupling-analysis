"""Texto de ``logs/extratibilidade_Pn.csv``: a razão de não resolvidos por repositório (G4)."""

import csv
import io
from collections.abc import Iterable
from typing import Final

from revarq.domain.validation.extractability import ExtractabilityRow

__all__ = ["HEADER", "render_extractability"]

HEADER: Final = (
    "repo_id",
    "linguagem",
    "snapshots",
    "arestas_medidas",
    "workspace",
    "alias",
    "externo",
    "nao_resolvidos",
    "razao",
    "limite",
    "dentro_do_limite",
)
_UNKNOWN: Final = "NA"
_RATIO_PLACES: Final = 4


def render_extractability(rows: Iterable[ExtractabilityRow], maximum: float) -> str:
    """CSV com uma linha por repositório; ``nao_resolvidos`` soma ``workspace`` e ``alias``.

    ``razao`` é ``NA`` sem nada a medir e ``inf`` com não resolvidos e nenhuma aresta medida;
    ``dentro_do_limite`` é 1 quando a razão não passa de ``limite``.
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(HEADER)
    writer.writerows(_cells(row, maximum) for row in rows)
    return buffer.getvalue()


def _cells(row: ExtractabilityRow, maximum: float) -> list[str]:
    ratio = row.ratio
    return [
        row.repo_id.value,
        _UNKNOWN if row.language is None else row.language.value,
        str(row.snapshots),
        str(row.measured_edges),
        str(row.workspace),
        str(row.alias),
        str(row.external),
        str(row.unresolved),
        _UNKNOWN if ratio is None else f"{ratio:.{_RATIO_PLACES}f}",
        f"{maximum:g}",
        "1" if ratio is None or ratio <= maximum else "0",
    ]
