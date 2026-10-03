"""Porta de renderização de gráficos descritos por dados."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_finite, require_non_blank

__all__ = [
    "ChartRenderer",
    "ChartSpec",
    "HistogramSpec",
    "LineSeries",
    "LinesSpec",
    "ScatterSpec",
]


@dataclass(frozen=True, slots=True)
class HistogramSpec:
    title: str
    x_label: str
    values: tuple[float, ...]
    bins: int = 20

    def __post_init__(self) -> None:
        require_non_blank(self.title, "title")
        if self.bins < 1:
            raise ContractViolation(f"bins must be at least 1, got {self.bins}")
        _require_all_finite(self.values, "values")


@dataclass(frozen=True, slots=True)
class LineSeries:
    label: str
    x: tuple[float, ...]
    y: tuple[float | None, ...]

    def __post_init__(self) -> None:
        _require_same_length(len(self.x), len(self.y), "x", "y")
        _require_all_finite(self.x, "x")
        _require_all_finite([value for value in self.y if value is not None], "y")


@dataclass(frozen=True, slots=True)
class LinesSpec:
    title: str
    x_label: str
    y_label: str
    series: tuple[LineSeries, ...]

    def __post_init__(self) -> None:
        require_non_blank(self.title, "title")


@dataclass(frozen=True, slots=True)
class ScatterSpec:
    title: str
    x_label: str
    y_label: str
    x: tuple[float, ...]
    y: tuple[float, ...]
    fit_line: bool = False

    def __post_init__(self) -> None:
        require_non_blank(self.title, "title")
        _require_same_length(len(self.x), len(self.y), "x", "y")
        _require_all_finite(self.x, "x")
        _require_all_finite(self.y, "y")


ChartSpec = HistogramSpec | LinesSpec | ScatterSpec


class ChartRenderer(Protocol):
    def render(self, spec: ChartSpec, target: Path) -> None:
        """Grava o gráfico como PNG em ``target``."""
        ...


def _require_same_length(first: int, second: int, first_name: str, second_name: str) -> None:
    if first != second:
        raise ContractViolation(
            f"{first_name} and {second_name} must have the same length, got {first} and {second}"
        )


def _require_all_finite(values: Sequence[float], name: str) -> None:
    for value in values:
        require_finite(value, name)
