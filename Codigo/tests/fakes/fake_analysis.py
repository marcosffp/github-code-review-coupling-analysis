"""Fakes das portas de análise: estatística roteirizada, renderizador e saída em memória."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path

from revarq.ports.analysis_sink import Cell, require_slug
from revarq.ports.chart_renderer import ChartSpec
from revarq.ports.statistical_tests import Correlation, Descriptives, Regression, Trend

__all__ = ["FakeAnalysisSink", "FakeChartRenderer", "FakeStatisticalTests"]


def _basic_descriptives(values: Sequence[float]) -> Descriptives:
    if not values:
        return Descriptives(0, None, None, None, None, None, None, None, None)
    mean = sum(values) / len(values)
    return Descriptives(len(values), mean, None, min(values), None, None, None, max(values), None)


def _empty_correlation(x: Sequence[float], y: Sequence[float]) -> Correlation:
    return Correlation(None, None, len(x))


def _no_trend(values: Sequence[float | None]) -> Trend:
    return Trend(None, None, "none", sum(value is not None for value in values))


def _empty_regression(
    y: Sequence[float], predictors: Mapping[str, Sequence[float | str]]
) -> Regression:
    return Regression((), None, len(y), ())


class FakeStatisticalTests:
    """Cada método devolve o que o teste roteirizou e registra as chamadas recebidas."""

    def __init__(
        self,
        descriptives: Callable[[Sequence[float]], Descriptives] = _basic_descriptives,
        spearman: Callable[[Sequence[float], Sequence[float]], Correlation] = _empty_correlation,
        trend: Callable[[Sequence[float | None]], Trend] = _no_trend,
        ols: Callable[
            [Sequence[float], Mapping[str, Sequence[float | str]]], Regression
        ] = _empty_regression,
    ) -> None:
        self._descriptives = descriptives
        self._spearman = spearman
        self._trend = trend
        self._ols = ols
        self.descriptives_calls: list[list[float]] = []
        self.spearman_calls: list[tuple[list[float], list[float]]] = []
        self.trend_calls: list[list[float | None]] = []
        self.ols_calls: list[tuple[list[float], dict[str, list[float | str]]]] = []

    def descriptives(self, values: Sequence[float]) -> Descriptives:
        self.descriptives_calls.append(list(values))
        return self._descriptives(values)

    def spearman(self, x: Sequence[float], y: Sequence[float]) -> Correlation:
        self.spearman_calls.append((list(x), list(y)))
        return self._spearman(x, y)

    def trend(self, values: Sequence[float | None]) -> Trend:
        self.trend_calls.append(list(values))
        return self._trend(values)

    def ols(
        self, y: Sequence[float], predictors: Mapping[str, Sequence[float | str]]
    ) -> Regression:
        self.ols_calls.append((list(y), {name: list(col) for name, col in predictors.items()}))
        return self._ols(y, predictors)


class FakeChartRenderer:
    def __init__(self) -> None:
        self.rendered: list[tuple[ChartSpec, Path]] = []

    def render(self, spec: ChartSpec, target: Path) -> None:
        self.rendered.append((spec, target))


class FakeAnalysisSink:
    def __init__(self) -> None:
        self.tables: dict[str, tuple[tuple[str, ...], list[tuple[Cell, ...]]]] = {}

    def table(self, name: str, header: Sequence[str], rows: Iterable[Sequence[Cell]]) -> None:
        require_slug(name)
        self.tables[name] = (tuple(header), [tuple(row) for row in rows])

    def chart_path(self, name: str) -> Path:
        require_slug(name)
        return Path(f"/fake/{name}.png")
