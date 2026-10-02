"""Estatísticas descritivas, Spearman e tendência calculadas com scipy."""

import collections
import math
from collections.abc import Mapping, Sequence

import numpy
from numpy.typing import NDArray
from scipy import stats

from revarq.adapters.analysis.numeric_inputs import require_finite_values, require_same_length
from revarq.ports.statistical_tests import (
    Correlation,
    Descriptives,
    Regression,
    Trend,
    TrendDirection,
)

__all__ = ["ScipyStatistics"]

_MIN_PAIRS_FOR_CORRELATION = 3
_MIN_POINTS_FOR_TREND = 4
_SIGNIFICANCE_LEVEL = 0.05
_MIN_VALUES_FOR_STD = 2
_MIN_VALUES_FOR_SKEWNESS = 3
_QUARTILES = (0.25, 0.5, 0.75)

_Floats = NDArray[numpy.float64]


class ScipyStatistics:
    """Implementa ``descriptives``, ``spearman`` e ``trend``; ``ols`` fica com outro adapter."""

    def descriptives(self, values: Sequence[float]) -> Descriptives:
        """Estatísticas descritivas; quartis por interpolação linear e assimetria amostral."""
        require_finite_values(values, "values")
        if not values:
            return Descriptives(0, None, None, None, None, None, None, None, None)
        data = numpy.asarray(values, dtype=float)
        q1, median, q3 = (float(q) for q in numpy.quantile(data, _QUARTILES))
        std = _sample_std(data)
        return Descriptives(
            n=len(data),
            mean=float(data.mean()),
            std=std,
            minimum=float(data.min()),
            q1=q1,
            median=median,
            q3=q3,
            maximum=float(data.max()),
            skewness=_sample_skewness(data, std),
        )

    def spearman(self, x: Sequence[float], y: Sequence[float]) -> Correlation:
        """Correlação de Spearman bicaudal; vazia com menos de 3 pares ou série constante."""
        require_same_length(x, y, "x and y")
        require_finite_values(x, "x")
        require_finite_values(y, "y")
        n = len(x)
        if n < _MIN_PAIRS_FOR_CORRELATION or _is_constant(x) or _is_constant(y):
            return Correlation(None, None, n)
        result = stats.spearmanr(x, y)
        return Correlation(float(result.statistic), float(result.pvalue), n)

    def trend(self, values: Sequence[float | None]) -> Trend:
        """Tendência de Mann-Kendall a 5% de significância.

        ``tau`` é o tau-b de Kendall contra a posição. Sem empates o p é o exato de
        ``kendalltau``. Com empates usa-se a aproximação normal clássica de Mann-Kendall:
        ``Var(S) = [n(n-1)(2n+5) - sum t(t-1)(2t+5)]/18`` (correção de empates),
        ``Z = (S - sinal(S))/sqrt(Var)`` (correção de continuidade) e p bicaudal normal.
        """
        positions, points = _valid_points(values)
        n = len(points)
        if n < _MIN_POINTS_FOR_TREND or _is_constant(points):
            return Trend(None, None, "none", n)
        tau = float(stats.kendalltau(positions, points).statistic)
        p_value = _trend_p_value(positions, points)
        return Trend(tau, p_value, _direction(tau, p_value), n)

    def ols(
        self, y: Sequence[float], predictors: Mapping[str, Sequence[float | str]]
    ) -> Regression:
        raise NotImplementedError


def _trend_p_value(positions: Sequence[int], points: Sequence[float]) -> float:
    if len(set(points)) == len(points):
        return float(stats.kendalltau(positions, points).pvalue)
    return _mann_kendall_normal_p(points)


def _mann_kendall_normal_p(points: Sequence[float]) -> float:
    s_statistic = _mann_kendall_s(points)
    variance = _mann_kendall_variance(points)
    z = (s_statistic - numpy.sign(s_statistic)) / math.sqrt(variance)
    return float(2 * stats.norm.sf(abs(z)))


def _mann_kendall_s(points: Sequence[float]) -> int:
    return sum(
        int(numpy.sign(later - earlier))
        for index, earlier in enumerate(points)
        for later in points[index + 1 :]
    )


def _mann_kendall_variance(points: Sequence[float]) -> float:
    n = len(points)
    ties = collections.Counter(points).values()
    tie_term = sum(t * (t - 1) * (2 * t + 5) for t in ties)
    return (n * (n - 1) * (2 * n + 5) - tie_term) / 18


def _valid_points(values: Sequence[float | None]) -> tuple[list[int], list[float]]:
    present = [(position, value) for position, value in enumerate(values) if value is not None]
    points = [value for _, value in present]
    require_finite_values(points, "values")
    return [position for position, _ in present], points


def _direction(tau: float, p_value: float) -> TrendDirection:
    if p_value >= _SIGNIFICANCE_LEVEL:
        return "none"
    return "increasing" if tau > 0 else "decreasing"


def _is_constant(values: Sequence[float]) -> bool:
    return len(set(values)) == 1


def _sample_std(data: _Floats) -> float | None:
    if len(data) < _MIN_VALUES_FOR_STD:
        return None
    return float(data.std(ddof=1))


def _sample_skewness(data: _Floats, std: float | None) -> float | None:
    if len(data) < _MIN_VALUES_FOR_SKEWNESS or not std:
        return None
    return float(stats.skew(data, bias=False))
