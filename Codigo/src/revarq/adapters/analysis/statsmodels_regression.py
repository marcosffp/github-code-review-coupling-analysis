"""Regressão linear por mínimos quadrados (OLS) com statsmodels."""

from collections.abc import Mapping, Sequence
from typing import Any

import numpy
import pandas
import statsmodels.api as sm

from revarq.adapters.analysis.numeric_inputs import require_finite_values
from revarq.domain.errors import ContractViolation
from revarq.ports.statistical_tests import Regression, RegressionTerm, UnestimableRegression

__all__ = ["StatsmodelsRegression"]

_INTERCEPT = "intercept"

_Column = Sequence[float | str]


class StatsmodelsRegression:
    """OLS com constante, erros padrão clássicos e variáveis categóricas como dummies.

    Colunas constantes são removidas e listadas em ``dropped``. Dados que não
    permitem um modelo estimável (poucas observações, colinearidade perfeita, resposta
    constante, nenhum preditor com variação) levantam ``UnestimableRegression``; entradas
    malformadas (tamanhos diferentes, NaN, coluna mista) levantam ``ContractViolation``.
    """

    def ols(self, y: Sequence[float], predictors: Mapping[str, _Column]) -> Regression:
        require_finite_values(y, "y")
        columns = _validated_columns(predictors, len(y))
        kept, dropped = _split_constant(columns)
        if not kept:
            raise UnestimableRegression("no variable predictors")
        design = _design_matrix(kept)
        _require_estimable(y, design)
        fit = sm.OLS(numpy.asarray(y, dtype=float), design).fit()
        return Regression(_terms(fit, design), float(fit.rsquared), len(y), dropped)


def _validated_columns(predictors: Mapping[str, _Column], n: int) -> dict[str, _Column]:
    for name, column in predictors.items():
        if len(column) != n:
            raise ContractViolation(f"predictor {name!r} has {len(column)} values, expected {n}")
        _require_homogeneous(name, column)
    return dict(predictors)


def _require_homogeneous(name: str, column: _Column) -> None:
    if _is_text(column):
        return
    if any(isinstance(value, str) for value in column):
        raise ContractViolation(f"predictor {name!r} mixes numbers and text")
    require_finite_values([value for value in column if not isinstance(value, str)], name)


def _is_text(column: _Column) -> bool:
    return len(column) > 0 and all(isinstance(value, str) for value in column)


def _split_constant(columns: Mapping[str, _Column]) -> tuple[dict[str, _Column], tuple[str, ...]]:
    kept = {name: column for name, column in columns.items() if len(set(column)) > 1}
    dropped = tuple(name for name in columns if name not in kept)
    return kept, dropped


def _design_matrix(columns: Mapping[str, _Column]) -> pandas.DataFrame:
    design = pandas.concat([_expand(name, column) for name, column in columns.items()], axis=1)
    design.insert(0, _INTERCEPT, 1.0)
    return design


def _expand(name: str, column: _Column) -> pandas.DataFrame:
    if _is_text(column):
        return pandas.get_dummies(
            pandas.Series(list(column), dtype=object), prefix=name, drop_first=True, dtype=float
        )
    return pandas.DataFrame({name: numpy.asarray(column, dtype=float)})


def _require_estimable(y: Sequence[float], design: pandas.DataFrame) -> None:
    n, parameters = len(y), design.shape[1]
    if n <= parameters:
        raise UnestimableRegression(
            f"OLS needs more observations than parameters: {n} <= {parameters}"
        )
    if len(set(y)) == 1:
        raise UnestimableRegression("OLS response is constant")
    if numpy.linalg.matrix_rank(design.to_numpy()) < parameters:
        raise UnestimableRegression("OLS predictors are perfectly collinear")


def _terms(fit: Any, design: pandas.DataFrame) -> tuple[RegressionTerm, ...]:
    return tuple(
        RegressionTerm(
            str(name),
            float(fit.params[name]),
            float(fit.bse[name]),
            float(fit.pvalues[name]),
        )
        for name in design.columns
    )
