"""Regressão linear por mínimos quadrados (OLS) com statsmodels."""

from collections.abc import Mapping, Sequence
from typing import Any

import numpy
import pandas
import statsmodels.api as sm

from revarq.adapters.analysis.design_matrix import (
    Column,
    design_matrix,
    split_constant,
    validated_columns,
)
from revarq.adapters.analysis.numeric_inputs import require_finite_values
from revarq.ports.statistical_tests import Regression, RegressionTerm, UnestimableRegression

__all__ = ["StatsmodelsRegression"]


class StatsmodelsRegression:
    """OLS com constante, erros padrão clássicos e variáveis categóricas como dummies.

    Colunas constantes são removidas e listadas em ``dropped``. Dados que não
    permitem um modelo estimável (poucas observações, colinearidade perfeita, resposta
    constante, nenhum preditor com variação) levantam ``UnestimableRegression``; entradas
    malformadas (tamanhos diferentes, NaN, coluna mista) levantam ``ContractViolation``.
    """

    def ols(self, y: Sequence[float], predictors: Mapping[str, Column]) -> Regression:
        require_finite_values(y, "y")
        columns = validated_columns(predictors, len(y))
        kept, dropped = split_constant(columns)
        if not kept:
            raise UnestimableRegression("no variable predictors")
        design = design_matrix(kept)
        _require_estimable(y, design)
        fit = sm.OLS(numpy.asarray(y, dtype=float), design).fit()
        return Regression(_terms(fit, design), float(fit.rsquared), len(y), dropped)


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
