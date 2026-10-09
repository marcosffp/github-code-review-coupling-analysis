"""Modelos mistos (statsmodels ``MixedLM``) e comparação de tendência linear versus quadrática."""

import warnings
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy
import pandas
from numpy.typing import NDArray
from scipy import stats
from statsmodels.regression.mixed_linear_model import MixedLM, MixedLMParams, VCSpec

from revarq.adapters.analysis.design_matrix import (
    INTERCEPT,
    Column,
    design_matrix,
    split_constant,
    validated_columns,
)
from revarq.adapters.analysis.numeric_inputs import require_finite_values, require_same_length
from revarq.adapters.analysis.random_intercept_ml import fit_random_intercept_ml
from revarq.adapters.analysis.scipy_statistics import ScipyStatistics
from revarq.domain.inference.mixed_fit import (
    FixedEffect,
    MixedFit,
    MixedMethod,
    MixedStatus,
    ModelChoice,
    TrendComparison,
)
from revarq.ports.statistical_tests import Trend

__all__ = ["StatsmodelsMixedModels"]

_MIN_GROUPS = 2
_MAX_ITERATIONS = 200
_BOUNDARY_RATIO = 1e-8
_SIGNIFICANCE_LEVEL = 0.05
_CONFIDENCE_LEVEL = 0.95
_SINGULAR_MARKERS = ("boundary", "singular", "not positive definite")

_Ints = NDArray[numpy.int64]


@dataclass(frozen=True, slots=True)
class _Problem:
    y: NDArray[numpy.float64]
    design: pandas.DataFrame
    group_codes: _Ints
    nested_codes: _Ints | None
    method: MixedMethod

    @property
    def n_groups(self) -> int:
        return int(self.group_codes.max()) + 1

    @property
    def n_nested(self) -> int:
        return 0 if self.nested_codes is None else int(self.nested_codes.max()) + 1


class StatsmodelsMixedModels:
    """Implementa ``MixedModels``.

    O RQ4 usa ``fit_mixed`` (REML) com intercepto aleatório por repositório e componente de
    variância por módulo aninhado; o RQ2 usa ``compare_trend_models`` (ML, tempo centrado) e
    ``trend_by_group`` (Mann-Kendall do ``ScipyStatistics``). O p e o IC dos efeitos fixos são
    de Wald (normal).
    """

    def __init__(self, scipy_statistics: ScipyStatistics | None = None) -> None:
        self._scipy = scipy_statistics or ScipyStatistics()

    def fit_mixed(
        self,
        y: Sequence[float],
        predictors: Mapping[str, Sequence[float | str]],
        groups: Sequence[str],
        nested_groups: Sequence[str] | None = None,
    ) -> MixedFit:
        return _fit_checked(y, predictors, groups, nested_groups, "reml")

    def compare_trend_models(
        self, y: Sequence[float], t: Sequence[float], groups: Sequence[str]
    ) -> TrendComparison:
        require_finite_values(t, "t")
        require_same_length(y, t, "y and t")
        centered = numpy.asarray(t, dtype=float) - (numpy.mean(t) if len(t) else 0.0)
        linear = _fit_checked(y, {"t": list(centered)}, groups, None, "ml")
        squares = {"t": list(centered), "t_squared": list(centered**2)}
        quadratic = _fit_checked(y, squares, groups, None, "ml")
        return _comparison(linear, quadratic)

    def trend_by_group(
        self, y: Sequence[float | None], t: Sequence[float], groups: Sequence[str]
    ) -> Mapping[str, Trend]:
        require_same_length(y, t, "y and t")
        require_same_length(y, groups, "y and groups")
        require_finite_values(t, "t")
        series: dict[str, list[tuple[float, float | None]]] = defaultdict(list)
        for value, time, group in zip(y, t, groups, strict=True):
            series[group].append((time, value))
        return {
            group: self._scipy.trend([value for _, value in sorted(points, key=_by_time)])
            for group, points in series.items()
        }


def _by_time(point: tuple[float, float | None]) -> float:
    return point[0]


def _fit_checked(
    y: Sequence[float],
    predictors: Mapping[str, Column],
    groups: Sequence[str],
    nested_groups: Sequence[str] | None,
    method: MixedMethod,
) -> MixedFit:
    require_finite_values(y, "y")
    require_same_length(y, groups, "y and groups")
    if nested_groups is not None:
        require_same_length(y, nested_groups, "y and nested_groups")
    kept, _ = split_constant(validated_columns(predictors, len(y)))
    design = design_matrix(kept) if kept else pandas.DataFrame({INTERCEPT: [1.0] * len(y)})
    n_groups = len(set(groups))
    n_nested = len(set(zip(groups, nested_groups, strict=True))) if nested_groups else 0
    early = _early_failure(len(y), design, n_groups, method)
    if early is not None:
        return _failure(early[0], early[1], method, (len(y), n_groups, n_nested))
    problem = _Problem(
        numpy.asarray(y, dtype=float),
        design,
        _codes(groups),
        None if nested_groups is None else _codes(list(zip(groups, nested_groups, strict=True))),
        method,
    )
    return _fit(problem)


def _early_failure(
    n: int, design: pandas.DataFrame, n_groups: int, method: MixedMethod
) -> tuple[MixedStatus, str] | None:
    parameters = design.shape[1]
    if n <= parameters:
        return "insufficient_data", f"{n} observations for {parameters} fixed effects"
    if n_groups < _MIN_GROUPS:
        return "single_group", "a random intercept needs at least 2 groups"
    if numpy.linalg.matrix_rank(design.to_numpy()) < parameters:
        return "rank_deficient", "fixed-effect predictors are perfectly collinear"
    return None


def _failure(
    status: MixedStatus, message: str, method: MixedMethod, sizes: tuple[int, int, int]
) -> MixedFit:
    """``sizes`` é (observações, grupos, grupos aninhados)."""
    return MixedFit(status, method, (), None, None, None, None, None, None, *sizes, message)


def _codes(labels: Sequence[object]) -> _Ints:
    mapping = {label: index for index, label in enumerate(sorted(set(labels), key=str))}
    return numpy.asarray([mapping[label] for label in labels], dtype=numpy.int64)


def _fit(problem: _Problem) -> MixedFit:
    """Ajusta o modelo; sem componente aninhado tenta duas partidas e fica com a melhor.

    A verossimilhança de um modelo misto pode ter ótimos locais, e qual deles o otimizador
    alcança a partir da partida padrão varia com a plataforma (BLAS e versões). Com duas
    partidas (a padrão e uma com a variância do intercepto aleatório igual à residual), o
    resultado deixa de depender disso.
    """
    if problem.method == "ml" and problem.nested_codes is None:
        return _fit_profiled(problem)
    model = _model(problem)
    best: tuple[float, Any, str] | None = None
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        for start in _starts(problem):
            try:
                result = model.fit(
                    start_params=start, reml=problem.method == "reml", maxiter=_MAX_ITERATIONS
                )
            except (numpy.linalg.LinAlgError, ValueError, ArithmeticError) as error:
                if start is None:
                    return _unconverged(problem, f"estimation failed: {error}")
                continue
            if bool(result.converged) and (best is None or result.llf > best[0]):
                best = (float(result.llf), result, " ".join(str(item.message) for item in caught))
    if best is None:
        return _unconverged(problem, "optimizer did not converge")
    return _result(problem, best[1], best[2])


def _fit_profiled(problem: _Problem) -> MixedFit:
    """ML exata do intercepto aleatório único, igual em qualquer plataforma."""
    exog = problem.design.to_numpy(dtype=float)
    fitted = fit_random_intercept_ml(problem.y, exog, problem.group_codes)
    if fitted is None:
        return _unconverged(problem, "fixed-effect covariance is not estimable")
    errors = numpy.sqrt(numpy.diag(fitted.beta_cov))
    if not numpy.all(numpy.isfinite(errors)) or numpy.any(errors <= 0):
        return _unconverged(problem, "fixed-effect covariance is not estimable")
    n = len(problem.y)
    n_parameters = exog.shape[1] + 2
    singular = _is_singular(fitted.group_variance, None, fitted.residual_variance, "")
    return MixedFit(
        "singular" if singular else "ok",
        problem.method,
        _effects(list(problem.design.columns), fitted.beta, errors),
        fitted.group_variance,
        None,
        fitted.residual_variance,
        fitted.log_likelihood,
        -2.0 * fitted.log_likelihood + 2.0 * n_parameters,
        -2.0 * fitted.log_likelihood + n_parameters * float(numpy.log(n)),
        n,
        problem.n_groups,
        problem.n_nested,
        "random-effect variance on the boundary" if singular else "",
    )


def _starts(problem: _Problem) -> tuple[MixedLMParams | None, ...]:
    if problem.nested_codes is not None:
        return (None,)
    n_fixed = problem.design.shape[1]
    alternative = MixedLMParams.from_components(
        fe_params=numpy.zeros(n_fixed), cov_re=numpy.ones((1, 1))
    )
    return (None, alternative)


def _unconverged(problem: _Problem, message: str) -> MixedFit:
    return _failure(
        "not_converged",
        message,
        problem.method,
        (len(problem.y), problem.n_groups, problem.n_nested),
    )


def _model(problem: _Problem) -> Any:
    n = len(problem.y)
    exog = problem.design.to_numpy(dtype=float)
    random_intercept = numpy.ones((n, 1))
    codes = problem.group_codes
    if problem.nested_codes is None:
        return MixedLM(problem.y, exog, groups=codes, exog_re=random_intercept)
    return MixedLM(
        problem.y,
        exog,
        groups=codes,
        exog_re=random_intercept,
        exog_vc=_nested_spec(codes, problem.nested_codes),
    )


def _nested_spec(groups: _Ints, nested: _Ints) -> VCSpec:
    matrices: list[NDArray[numpy.float64]] = []
    names: list[list[str]] = []
    for group in range(int(groups.max()) + 1):
        members = nested[groups == group]
        levels = numpy.unique(members)
        matrices.append((members[:, None] == levels[None, :]).astype(float))
        names.append([f"nested_{level}" for level in levels])
    return VCSpec(["nested"], [names], [matrices])


def _result(problem: _Problem, fit: Any, messages: str) -> MixedFit:
    params = numpy.asarray(fit.fe_params, dtype=float)
    errors = numpy.asarray(fit.bse_fe, dtype=float)
    if not numpy.all(numpy.isfinite(errors)) or numpy.any(errors <= 0):
        return _unconverged(problem, "fixed-effect covariance is not estimable")
    group_variance = float(numpy.asarray(fit.cov_re)[0, 0])
    nested_variance = None if problem.nested_codes is None else float(fit.vcomp[0])
    residual = float(fit.scale)
    singular = _is_singular(group_variance, nested_variance, residual, messages)
    ml = problem.method == "ml"
    return MixedFit(
        "singular" if singular else "ok",
        problem.method,
        _effects(list(problem.design.columns), params, errors),
        group_variance,
        nested_variance,
        residual,
        float(fit.llf),
        float(fit.aic) if ml else None,
        float(fit.bic) if ml else None,
        len(problem.y),
        problem.n_groups,
        problem.n_nested,
        "random-effect variance on the boundary" if singular else "",
    )


def _is_singular(
    group_variance: float, nested_variance: float | None, residual: float, messages: str
) -> bool:
    variances = [group_variance, residual] + ([] if nested_variance is None else [nested_variance])
    boundary = min(variances) <= _BOUNDARY_RATIO * sum(variances)
    return boundary or any(marker in messages.lower() for marker in _SINGULAR_MARKERS)


def _effects(
    names: list[object], params: NDArray[numpy.float64], errors: NDArray[numpy.float64]
) -> tuple[FixedEffect, ...]:
    critical = float(stats.norm.ppf(0.5 + _CONFIDENCE_LEVEL / 2))
    return tuple(
        FixedEffect(
            str(name),
            float(params[index]),
            float(errors[index]),
            float(params[index] - critical * errors[index]),
            float(params[index] + critical * errors[index]),
            float(2 * stats.norm.sf(abs(params[index] / errors[index]))),
        )
        for index, name in enumerate(names)
    )


def _comparison(linear: MixedFit, quadratic: MixedFit) -> TrendComparison:
    if not (linear.usable and quadratic.usable):
        return TrendComparison(linear, quadratic, None, None, None, None, None)
    statistic = max(0.0, 2 * (_likelihood(quadratic) - _likelihood(linear)))
    p_value = float(stats.chi2.sf(statistic, df=1))
    return TrendComparison(
        linear,
        quadratic,
        statistic,
        p_value,
        "quadratic" if p_value < _SIGNIFICANCE_LEVEL else "linear",
        _lower(linear.aic, quadratic.aic),
        _lower(linear.bic, quadratic.bic),
    )


def _likelihood(fit: MixedFit) -> float:
    return fit.log_likelihood if fit.log_likelihood is not None else float("-inf")


def _lower(linear: float | None, quadratic: float | None) -> ModelChoice | None:
    if linear is None or quadratic is None:
        return None
    return "quadratic" if quadratic < linear else "linear"
