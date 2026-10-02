"""Estatísticas descritivas, Spearman e tendência calculadas com scipy."""

from collections.abc import Mapping, Sequence

import numpy
from numpy.typing import NDArray
from scipy import stats

from revarq.adapters.analysis.numeric_inputs import require_finite_values, require_same_length
from revarq.ports.statistical_tests import Correlation, Descriptives, Regression, Trend

__all__ = ["ScipyStatistics"]

_MIN_PAIRS_FOR_CORRELATION = 3
_MIN_VALUES_FOR_STD = 2
_MIN_VALUES_FOR_SKEWNESS = 3
_QUARTILES = (0.25, 0.5, 0.75)

_Floats = NDArray[numpy.float64]


class ScipyStatistics:
    """Implementa ``descriptives`` e ``spearman``; ``ols`` fica com outro adapter."""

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
        raise NotImplementedError

    def ols(
        self, y: Sequence[float], predictors: Mapping[str, Sequence[float | str]]
    ) -> Regression:
        raise NotImplementedError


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
