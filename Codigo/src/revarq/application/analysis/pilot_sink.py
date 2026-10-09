"""Saída das análises do piloto: mesmos números, rotulados como exploratórias."""

from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Final

from revarq.ports.analysis_sink import AnalysisSink, Cell

__all__ = ["PILOT_CLASS", "PILOT_PREFIX", "PilotSink"]

PILOT_PREFIX: Final = "piloto_"
PILOT_CLASS: Final = "exploratoria_piloto"


class PilotSink:
    """Decora um ``AnalysisSink``: prefixa o nome com ``piloto_`` e acrescenta ``classe``.

    As análises do piloto (RQ1 a RQ4 sobre ``metricas_pr`` e ``delta_pr``) continuam calculando
    exatamente o que calculavam; só o destino e o rótulo mudam, para não se confundirem com as
    análises do protocolo.
    """

    def __init__(self, inner: AnalysisSink) -> None:
        self._inner = inner

    def table(self, name: str, header: Sequence[str], rows: Iterable[Sequence[Cell]]) -> None:
        labelled = ([*row, PILOT_CLASS] for row in rows)
        self._inner.table(f"{PILOT_PREFIX}{name}", [*header, "classe"], labelled)

    def chart_path(self, name: str) -> Path:
        return self._inner.chart_path(f"{PILOT_PREFIX}{name}")
