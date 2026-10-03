"""Renderização de gráficos em PNG com matplotlib (backend ``Agg``, sem janelas)."""

import os
import tempfile
from pathlib import Path
from typing import Any

import matplotlib
import numpy

matplotlib.use("Agg")

from matplotlib import pyplot

from revarq.ports.chart_renderer import (
    ChartSpec,
    HistogramSpec,
    LinesSpec,
    ScatterSpec,
)

__all__ = ["MatplotlibChartRenderer"]

_DPI = 150
_FIGURE_SIZE = (7.0, 4.5)
_MIN_POINTS_FOR_FIT = 2


class MatplotlibChartRenderer:
    """Desenha o gráfico descrito pela spec e grava o PNG de forma atômica."""

    def render(self, spec: ChartSpec, target: Path) -> None:
        figure, axes = pyplot.subplots(figsize=_FIGURE_SIZE)
        try:
            _draw(spec, axes)
            axes.set_title(spec.title)
            figure.tight_layout()
            _save_atomically(figure, target)
        finally:
            pyplot.close(figure)


def _draw(spec: ChartSpec, axes: Any) -> None:
    if isinstance(spec, HistogramSpec):
        _draw_histogram(spec, axes)
    elif isinstance(spec, LinesSpec):
        _draw_lines(spec, axes)
    else:
        _draw_scatter(spec, axes)


def _draw_histogram(spec: HistogramSpec, axes: Any) -> None:
    axes.hist(list(spec.values), bins=spec.bins)
    axes.set_xlabel(spec.x_label)
    axes.set_ylabel("Frequência")


def _draw_lines(spec: LinesSpec, axes: Any) -> None:
    for series in spec.series:
        gaps_as_nan = [numpy.nan if value is None else value for value in series.y]
        axes.plot(series.x, gaps_as_nan, marker="o", markersize=3, linewidth=1, label=series.label)
    axes.set_xlabel(spec.x_label)
    axes.set_ylabel(spec.y_label)


def _draw_scatter(spec: ScatterSpec, axes: Any) -> None:
    axes.scatter(spec.x, spec.y, s=12, alpha=0.7)
    if spec.fit_line:
        _draw_fit_line(spec, axes)
    axes.set_xlabel(spec.x_label)
    axes.set_ylabel(spec.y_label)


def _draw_fit_line(spec: ScatterSpec, axes: Any) -> None:
    if len(spec.x) < _MIN_POINTS_FOR_FIT or len(set(spec.x)) == 1:
        return
    slope, intercept = numpy.polyfit(spec.x, spec.y, 1)
    low, high = min(spec.x), max(spec.x)
    axes.plot([low, high], [slope * low + intercept, slope * high + intercept], color="tab:red")


def _save_atomically(figure: Any, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        dir=target.parent, prefix=f".{target.name}.", suffix=".tmp"
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        figure.savefig(temporary, format="png", dpi=_DPI)
        os.replace(temporary, target)  # noqa: PTH105
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
