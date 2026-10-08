"""Resíduos de um OLS com dummies, com statsmodels."""

import warnings
from collections.abc import Sequence

import numpy
import pandas
import statsmodels.api as sm
from numpy.typing import NDArray
from statsmodels.tools.sm_exceptions import SingularMatrixWarning

from revarq.adapters.analysis.numeric_inputs import require_finite_values
from revarq.domain.errors import ContractViolation

__all__ = ["StatsmodelsResiduals"]


class StatsmodelsResiduals:
    """Implementa ``RegressionResiduals`` com ``sm.OLS``.

    O OLS usa a pseudo-inversa, então colunas constantes ou colineares não quebram o ajuste e
    o resíduo é o mesmo de qualquer base do mesmo espaço. A categoria de referência de cada
    coluna categórica é a primeira em ordem alfabética (``drop_first``).
    """

    def residuals(
        self,
        response: Sequence[float],
        numeric: Sequence[Sequence[float]],
        categorical: Sequence[Sequence[str]],
    ) -> list[float]:
        if not response:
            return []
        require_finite_values(response, "response")
        for column in numeric:
            require_finite_values(column, "numeric column")
            _require_length(len(column), len(response))
        for labels in categorical:
            _require_length(len(labels), len(response))
        design = _design(len(response), numeric, categorical)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SingularMatrixWarning)  # esperado: colunas colineares
            fit = sm.OLS(numpy.asarray(response, dtype=float), design).fit()
        return [float(value) for value in fit.resid]


def _require_length(found: int, expected: int) -> None:
    if found != expected:
        raise ContractViolation(f"column has {found} values, expected {expected}")


def _design(
    size: int, numeric: Sequence[Sequence[float]], categorical: Sequence[Sequence[str]]
) -> NDArray[numpy.float64]:
    parts = [numpy.ones((size, 1))]
    parts.extend(numpy.asarray(column, dtype=float).reshape(size, 1) for column in numeric)
    for labels in categorical:
        dummies = pandas.get_dummies(pandas.Series(list(labels)), drop_first=True, dtype=float)
        parts.append(dummies.to_numpy())
    return numpy.hstack(parts)
