"""Composição dos adapters de estatística atrás da porta ``StatisticalTests``."""

from collections.abc import Mapping, Sequence

from revarq.adapters.analysis.scipy_statistics import ScipyStatistics
from revarq.adapters.analysis.statsmodels_regression import StatsmodelsRegression
from revarq.ports.statistical_tests import Correlation, Descriptives, Regression, Trend

__all__ = ["AnalysisStatistics"]


class AnalysisStatistics:
    """Delega descritivas, Spearman e tendência ao scipy e a regressão ao statsmodels."""

    def __init__(
        self,
        scipy_statistics: ScipyStatistics | None = None,
        regression: StatsmodelsRegression | None = None,
    ) -> None:
        self._scipy = scipy_statistics or ScipyStatistics()
        self._regression = regression or StatsmodelsRegression()

    def descriptives(self, values: Sequence[float]) -> Descriptives:
        return self._scipy.descriptives(values)

    def spearman(self, x: Sequence[float], y: Sequence[float]) -> Correlation:
        return self._scipy.spearman(x, y)

    def trend(self, values: Sequence[float | None]) -> Trend:
        return self._scipy.trend(values)

    def ols(
        self, y: Sequence[float], predictors: Mapping[str, Sequence[float | str]]
    ) -> Regression:
        return self._regression.ols(y, predictors)
