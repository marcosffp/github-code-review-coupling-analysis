"""OLS e logística com erro padrão agrupado por repositório (statsmodels)."""

import warnings
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy
import pandas
import statsmodels.api as sm
from numpy.typing import NDArray
from scipy import stats
from statsmodels.tools.sm_exceptions import PerfectSeparationError

from revarq.adapters.analysis.design_matrix import (
    Column,
    design_matrix,
    split_constant,
    validated_columns,
)
from revarq.adapters.analysis.numeric_inputs import require_finite_values, require_same_length
from revarq.domain.errors import ContractViolation
from revarq.domain.inference.regression_fit import (
    CoefficientEstimate,
    RegressionFit,
    RegressionKind,
    RegressionStatus,
)

__all__ = ["StatsmodelsClusteredRegression"]

_CONFIDENCE_LEVEL = 0.95
_MAX_ITERATIONS = 100
_MIN_CLUSTERS = 2
_SEPARATION_TOLERANCE = 1e-6

_Floats = NDArray[numpy.float64]


@dataclass(frozen=True, slots=True)
class _Problem:
    """Entrada validada: resposta, matriz de desenho, rótulos de cluster e colunas descartadas."""

    kind: RegressionKind
    y: _Floats
    design: pandas.DataFrame
    codes: NDArray[numpy.int64]
    dropped: tuple[str, ...]

    @property
    def n_clusters(self) -> int:
        return int(self.codes.max()) + 1


class StatsmodelsClusteredRegression:
    """Implementa ``ClusteredRegression``.

    A covariância agrupada é a CR1 do statsmodels (``cov_type="cluster"``,
    ``use_correction=True``): ``G/(G-1) * (N-1)/(N-k)`` vezes o sanduíche
    ``(X'X)^-1 [sum_g X_g' u_g u_g' X_g] (X'X)^-1``.
    O p e o IC saem de uma distribuição t com ``G-1`` graus de liberdade, a leitura prudente
    quando há poucos repositórios; o erro padrão clássico vai ao lado como robustez.
    """

    def fit_ols(
        self,
        y: Sequence[float],
        predictors: Mapping[str, Sequence[float | str]],
        clusters: Sequence[str],
    ) -> RegressionFit:
        problem = _prepare("ols", y, predictors, clusters)
        if isinstance(problem, RegressionFit):
            return problem
        if len(set(y)) == 1:
            return _failure(problem, "singular", "OLS response is constant")
        return _fit(problem, _fit_ols)

    def fit_logit(
        self,
        y: Sequence[float],
        predictors: Mapping[str, Sequence[float | str]],
        clusters: Sequence[str],
    ) -> RegressionFit:
        if any(value not in (0, 1) for value in y):
            raise ContractViolation("logit response must contain only 0 and 1")
        problem = _prepare("logit", y, predictors, clusters)
        if isinstance(problem, RegressionFit):
            return problem
        if len(set(y)) == 1:
            return _failure(problem, "separation", "logit response has a single class")
        return _fit(problem, _fit_logit)

    def wild_cluster_score_pvalue(  # noqa: PLR0913, PLR0917 - o ajuste e a semente do sorteio
        self,
        y: Sequence[float],
        predictors: Mapping[str, Sequence[float | str]],
        clusters: Sequence[str],
        term: str,
        replicates: int,
        seed: int,
    ) -> float | None:
        """p do ``term`` da logística pelo *wild cluster bootstrap* de escore (restrito).

        Ajusta a logística sem o termo, forma o escore do termo (resíduo ``y - p0`` vezes o termo
        já ortogonalizado às demais colunas, com os pesos ``p0 (1 - p0)``), soma por repositório e
        sorteia pesos de Rademacher por repositório. A estatística é ``soma(w_g u_g) / raiz(soma
        u_g²)`` e o p é a fração das reamostragens com ``|t*| >= |t|``. É o teste que se usa com
        poucos repositórios, onde o erro padrão agrupado é otimista. ``None`` se o termo não existe,
        o ajuste restrito falha ou o escore não varia.
        """
        if any(value not in (0, 1) for value in y):
            raise ContractViolation("logit response must contain only 0 and 1")
        problem = _prepare("logit", y, predictors, clusters)
        if isinstance(problem, RegressionFit) or term not in problem.design.columns:
            return None
        if len(set(y)) == 1:  # uma classe só: não há o que testar
            return None
        return _wild_score_p(problem, term, replicates, seed)


def _prepare(
    kind: RegressionKind,
    y: Sequence[float],
    predictors: Mapping[str, Column],
    clusters: Sequence[str],
) -> _Problem | RegressionFit:
    require_finite_values(y, "y")
    require_same_length(y, clusters, "y and clusters")
    columns = validated_columns(predictors, len(y))
    kept, dropped = split_constant(columns)
    n, n_clusters = len(y), len(set(clusters))
    early = _early_failure(kind, n, n_clusters, dropped, bool(kept))
    if early is not None:
        return early
    design = design_matrix(kept)
    codes = numpy.unique(numpy.asarray(clusters), return_inverse=True)[1].astype(numpy.int64)
    problem = _Problem(kind, numpy.asarray(y, dtype=float), design, codes, dropped)
    return _design_failure(problem) or problem


def _early_failure(
    kind: RegressionKind, n: int, n_clusters: int, dropped: tuple[str, ...], has_predictors: bool
) -> RegressionFit | None:
    def fail(status: RegressionStatus, message: str) -> RegressionFit:
        return RegressionFit(kind, status, (), None, n, n_clusters, dropped, message)

    if n == 0:
        return fail("insufficient_data", "no observations")
    if n_clusters < _MIN_CLUSTERS:
        return fail("single_cluster", "clustered errors need at least 2 clusters")
    if not has_predictors:
        return fail("singular", "no variable predictors")
    return None


def _design_failure(problem: _Problem) -> RegressionFit | None:
    n, parameters = len(problem.y), problem.design.shape[1]
    if n <= parameters:
        return _failure(problem, "insufficient_data", f"{n} observations for {parameters} terms")
    if numpy.linalg.matrix_rank(problem.design.to_numpy()) < parameters:
        return _failure(problem, "singular", "predictors are perfectly collinear")
    return None


def _failure(problem: _Problem, status: RegressionStatus, message: str) -> RegressionFit:
    return RegressionFit(
        problem.kind, status, (), None, len(problem.y), problem.n_clusters, problem.dropped, message
    )


def _cluster_options(problem: _Problem) -> dict[str, Any]:
    return {"groups": problem.codes, "use_correction": True}


def _fit_ols(problem: _Problem) -> RegressionFit:
    model = sm.OLS(problem.y, problem.design)
    clustered = model.fit(cov_type="cluster", cov_kwds=_cluster_options(problem), use_t=True)
    classic = model.fit()
    return _result(problem, clustered, classic.bse, float(clustered.rsquared))


def _fit_logit(problem: _Problem) -> RegressionFit:
    model = sm.Logit(problem.y, problem.design)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            classic = model.fit(disp=0, maxiter=_MAX_ITERATIONS)
            clustered = model.fit(
                disp=0,
                maxiter=_MAX_ITERATIONS,
                cov_type="cluster",
                cov_kwds=_cluster_options(problem),
            )
        except PerfectSeparationError:
            return _failure(problem, "separation", "perfect separation")
        except numpy.linalg.LinAlgError:
            return _failure(problem, "singular", "singular information matrix")
    messages = " ".join(str(item.message) for item in caught)
    failure = _logit_failure(problem, classic, messages)
    if failure is not None:
        return failure
    return _result(problem, clustered, classic.bse, float(classic.prsquared))


def _logit_failure(problem: _Problem, fit: Any, messages: str) -> RegressionFit | None:
    if "Perfect separation" in messages or _fits_perfectly(problem, fit):
        return _failure(problem, "separation", "perfect separation")
    if not bool(fit.mle_retvals.get("converged", False)):
        return _failure(problem, "not_converged", "maximum likelihood did not converge")
    return None


def _fits_perfectly(problem: _Problem, fit: Any) -> bool:
    return bool(numpy.max(numpy.abs(fit.predict() - problem.y)) < _SEPARATION_TOLERANCE)


def _fit(problem: _Problem, fitter: Any) -> RegressionFit:
    try:
        return fitter(problem)  # type: ignore[no-any-return]
    except (numpy.linalg.LinAlgError, ArithmeticError) as error:
        return _failure(problem, "singular", f"estimation failed: {error}")


def _result(
    problem: _Problem, clustered: Any, classic_errors: Any, r_squared: float
) -> RegressionFit:
    errors = numpy.asarray(clustered.bse, dtype=float)
    params = numpy.asarray(clustered.params, dtype=float)
    classic_array = numpy.asarray(classic_errors, dtype=float)
    if not numpy.all(numpy.isfinite(errors)) or numpy.any(errors <= 0):
        return _failure(problem, "singular", "clustered covariance is not estimable")
    terms = tuple(
        _term(
            name,
            float(params[index]),
            float(errors[index]),
            float(classic_array[index]),
            problem.n_clusters - 1,
        )
        for index, name in enumerate(problem.design.columns)
    )
    return RegressionFit(
        problem.kind,
        "ok",
        terms,
        r_squared,
        len(problem.y),
        problem.n_clusters,
        problem.dropped,
    )


def _term(
    name: object,
    coefficient: float,
    std_error: float,
    classic: float,
    degrees: int,
) -> CoefficientEstimate:
    p_value = float(2 * stats.t.sf(abs(coefficient / std_error), df=degrees))
    margin = float(stats.t.ppf(0.5 + _CONFIDENCE_LEVEL / 2, df=degrees)) * std_error
    return CoefficientEstimate(
        str(name),
        coefficient,
        std_error,
        classic,
        coefficient - margin,
        coefficient + margin,
        p_value,
    )


def _wild_score_p(problem: _Problem, term: str, replicates: int, seed: int) -> float | None:
    restricted = problem.design.drop(columns=[term]).to_numpy(dtype=float)
    x = problem.design[term].to_numpy(dtype=float)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            p0 = sm.Logit(problem.y, restricted).fit(disp=0, maxiter=_MAX_ITERATIONS).predict()
    except (PerfectSeparationError, numpy.linalg.LinAlgError, ValueError):
        return None
    weight = numpy.sqrt(p0 * (1 - p0))
    beta = numpy.linalg.lstsq(restricted * weight[:, None], x * weight, rcond=None)[0]
    score = (problem.y - p0) * (x - restricted @ beta)
    by_cluster = numpy.bincount(problem.codes, weights=score)
    scale = float(numpy.sqrt(numpy.sum(by_cluster**2)))
    if scale <= 0:
        return None
    observed = abs(float(by_cluster.sum())) / scale
    signs = numpy.random.default_rng(seed).choice([-1.0, 1.0], size=(replicates, len(by_cluster)))
    extreme = numpy.abs(signs @ by_cluster) / scale >= observed - 1e-12
    return float((1 + extreme.sum()) / (replicates + 1))
