"""Porta de saída das análises: tabelas e caminhos de gráficos."""

import re
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Protocol

from revarq.domain.errors import ContractViolation

__all__ = ["AnalysisSink", "Cell", "require_slug"]

Cell = float | int | str | None

_SLUG_PATTERN = re.compile(r"[a-z0-9_]+")


class AnalysisSink(Protocol):
    def table(self, name: str, header: Sequence[str], rows: Iterable[Sequence[Cell]]) -> None:
        """Grava a tabela ``name``; ``None`` é uma célula vazia."""
        ...

    def chart_path(self, name: str) -> Path:
        """Caminho do PNG do gráfico ``name``."""
        ...


def require_slug(name: str) -> None:
    """Exige um nome de saída no formato ``[a-z0-9_]+``."""
    if _SLUG_PATTERN.fullmatch(name) is None:
        raise ContractViolation(f"output name must match [a-z0-9_]+, got {name!r}")
