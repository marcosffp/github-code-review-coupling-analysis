import math

import numpy
import pytest
import statsmodels.api as sm
from scipy import stats

from revarq.adapters.analysis.statsmodels_clustered import StatsmodelsClusteredRegression
from revarq.domain.errors import ContractViolation
from revarq.domain.inference.regression_fit import RegressionFit

_TOLERANCE = 1e-9


def _clustered_data(
    seed: int = 7, n_clusters: int = 12, per_cluster: int = 15
) -> tuple[list[float], dict[str, list[float | str]], list[str]]:
    rng = numpy.random.default_rng(seed)
    labels = numpy.repeat([f"repo{index}" for index in range(n_clusters)], per_cluster)
    shock = numpy.repeat(rng.normal(scale=1.0, size=n_clusters), per_cluster)
    x1 = rng.normal(size=labels.size)
    x2 = rng.normal(size=labels.size) + shock
    y = 1.0 + 2.0 * x1 - 0.5 * x2 + shock + rng.normal(scale=0.5, size=labels.size)
    return list(y), {"x1": list(x1), "x2": list(x2)}, [str(label) for label in labels]


def _design(predictors: dict[str, list[float | str]]) -> numpy.ndarray:
    columns = [numpy.asarray(column, dtype=float) for column in predictors.values()]
    return numpy.column_stack([numpy.ones(len(columns[0])), *columns])


def test_ols_matches_statsmodels_cluster_covariance() -> None:
    y, predictors, clusters = _clustered_data()
    result = StatsmodelsClusteredRegression().fit_ols(y, predictors, clusters)

    codes = numpy.unique(clusters, return_inverse=True)[1]
    design = _design(predictors)
    clustered = sm.OLS(numpy.asarray(y), design).fit(
        cov_type="cluster", cov_kwds={"groups": codes, "use_correction": True}, use_t=True
    )
    classic = sm.OLS(numpy.asarray(y), design).fit()

    assert result.ok
    assert result.kind == "ols"
    assert [term.name for term in result.terms] == ["intercept", "x1", "x2"]
    for index, term in enumerate(result.terms):
        assert term.coefficient == pytest.approx(clustered.params[index], abs=_TOLERANCE)
        assert term.std_error == pytest.approx(clustered.bse[index], abs=_TOLERANCE)
        assert term.classic_std_error == pytest.approx(classic.bse[index], abs=_TOLERANCE)
        assert term.p_value == pytest.approx(clustered.pvalues[index], abs=1e-9)
        low, high = clustered.conf_int()[index]
        assert (term.ci_low, term.ci_high) == pytest.approx((low, high), abs=1e-9)
    assert result.r_squared == pytest.approx(clustered.rsquared, abs=_TOLERANCE)
    assert (result.n, result.n_clusters) == (180, 12)


def test_ols_cluster_error_is_the_cr1_sandwich_computed_by_hand() -> None:
    # Vcov = G/(G-1) * (N-1)/(N-k) * (X'X)^-1 [sum_g X_g' u_g u_g' X_g] (X'X)^-1.
    y, predictors, clusters = _clustered_data(seed=3, n_clusters=9, per_cluster=8)
    result = StatsmodelsClusteredRegression().fit_ols(y, predictors, clusters)

    x = _design(predictors)
    target = numpy.asarray(y)
    bread = numpy.linalg.inv(x.T @ x)
    residual = target - x @ (bread @ x.T @ target)
    meat = numpy.zeros((x.shape[1], x.shape[1]))
    for label in set(clusters):
        mask = numpy.asarray([c == label for c in clusters])
        score = x[mask].T @ residual[mask]
        meat += numpy.outer(score, score)
    n, k, groups = len(y), x.shape[1], 9
    factor = groups / (groups - 1) * (n - 1) / (n - k)
    expected = numpy.sqrt(numpy.diag(factor * bread @ meat @ bread))

    assert [term.std_error for term in result.terms] == pytest.approx(list(expected), abs=1e-9)


def test_ols_confidence_interval_uses_t_with_clusters_minus_one_degrees() -> None:
    y, predictors, clusters = _clustered_data(n_clusters=6)
    term = StatsmodelsClusteredRegression().fit_ols(y, predictors, clusters).terms[1]

    critical = stats.t.ppf(0.975, df=5)
    assert term.ci_high - term.coefficient == pytest.approx(critical * term.std_error, abs=1e-9)


def test_ols_recovers_the_known_effect_on_a_large_sample() -> None:
    y, predictors, clusters = _clustered_data(seed=11, n_clusters=40, per_cluster=40)
    result = StatsmodelsClusteredRegression().fit_ols(y, predictors, clusters)

    slope = result.term("x1")
    assert slope is not None
    assert slope.coefficient == pytest.approx(2.0, abs=0.1)
    assert slope.ci_low < 2.0 < slope.ci_high
    assert slope.p_value < 1e-6


def test_ols_text_predictor_becomes_dummies() -> None:
    y, predictors, clusters = _clustered_data()
    kind: list[float | str] = ["a", "b", "c"] * 60
    result = StatsmodelsClusteredRegression().fit_ols(y, {**predictors, "kind": kind}, clusters)

    assert result.ok
    assert [term.name for term in result.terms][-2:] == ["kind_b", "kind_c"]


def test_ols_constant_column_is_dropped_and_reported() -> None:
    y, predictors, clusters = _clustered_data()
    result = StatsmodelsClusteredRegression().fit_ols(
        y, {**predictors, "flat": [4.0] * len(y)}, clusters
    )

    assert result.ok
    assert result.dropped == ("flat",)
    assert "flat" not in [term.name for term in result.terms]


def test_ols_single_cluster_is_marked_without_raising() -> None:
    y, predictors, _ = _clustered_data()
    result = StatsmodelsClusteredRegression().fit_ols(y, predictors, ["only"] * len(y))

    assert result.status == "single_cluster"
    assert result.terms == ()
    assert (result.n, result.n_clusters) == (len(y), 1)
    assert "cluster" in result.message


def test_ols_with_only_constant_predictors_is_singular() -> None:
    result = StatsmodelsClusteredRegression().fit_ols(
        [1.0, 2.0, 3.0, 4.0], {"flat": [1.0] * 4}, ["a", "a", "b", "b"]
    )

    assert result.status == "singular"
    assert result.dropped == ("flat",)


def test_ols_perfectly_collinear_predictors_are_singular() -> None:
    x = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    result = StatsmodelsClusteredRegression().fit_ols(
        [2.0, 1.0, 4.0, 3.0, 6.0, 5.0], {"x": x, "twice": [2 * v for v in x]}, list("aabbcc")
    )

    assert result.status == "singular"
    assert result.terms == ()


def test_ols_with_constant_response_is_singular() -> None:
    result = StatsmodelsClusteredRegression().fit_ols(
        [3.0] * 6, {"x": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]}, list("aabbcc")
    )

    assert result.status == "singular"


def test_ols_with_no_more_observations_than_parameters_has_insufficient_data() -> None:
    result = StatsmodelsClusteredRegression().fit_ols([1.0, 2.0], {"x": [1.0, 2.0]}, ["a", "b"])

    assert result.status == "insufficient_data"
    assert result.n == 2


def test_ols_empty_input_has_insufficient_data() -> None:
    result = StatsmodelsClusteredRegression().fit_ols([], {"x": []}, [])

    assert result.status == "insufficient_data"
    assert result.n == 0


def test_malformed_inputs_raise_contract_violation() -> None:
    model = StatsmodelsClusteredRegression()
    with pytest.raises(ContractViolation):
        model.fit_ols([1.0, 2.0, 3.0], {"x": [1.0, 2.0, 3.0]}, ["a", "b"])
    with pytest.raises(ContractViolation):
        model.fit_ols([1.0, math.nan, 3.0], {"x": [1.0, 2.0, 3.0]}, ["a", "b", "c"])
    with pytest.raises(ContractViolation):
        model.fit_ols([1.0, 2.0, 3.0], {"x": [1.0, 2.0]}, ["a", "b", "c"])


def _logit_data(seed: int = 5) -> tuple[list[float], dict[str, list[float | str]], list[str]]:
    rng = numpy.random.default_rng(seed)
    n_clusters, per_cluster = 10, 30
    clusters = numpy.repeat([f"repo{index}" for index in range(n_clusters)], per_cluster)
    shock = numpy.repeat(rng.normal(scale=0.5, size=n_clusters), per_cluster)
    x = rng.normal(size=clusters.size)
    probability = 1 / (1 + numpy.exp(-(-0.3 + 1.2 * x + shock)))
    y = (rng.uniform(size=clusters.size) < probability).astype(float)
    return list(y), {"x": list(x)}, [str(label) for label in clusters]


def test_logit_matches_statsmodels_cluster_covariance() -> None:
    y, predictors, clusters = _logit_data()
    result = StatsmodelsClusteredRegression().fit_logit(y, predictors, clusters)

    codes = numpy.unique(clusters, return_inverse=True)[1]
    design = _design(predictors)
    clustered = sm.Logit(numpy.asarray(y), design).fit(
        disp=0, cov_type="cluster", cov_kwds={"groups": codes, "use_correction": True}
    )
    classic = sm.Logit(numpy.asarray(y), design).fit(disp=0)

    assert result.ok
    assert result.kind == "logit"
    for index, term in enumerate(result.terms):
        assert term.coefficient == pytest.approx(clustered.params[index], abs=1e-6)
        assert term.std_error == pytest.approx(clustered.bse[index], abs=1e-6)
        assert term.classic_std_error == pytest.approx(classic.bse[index], abs=1e-6)
    assert result.r_squared == pytest.approx(classic.prsquared, abs=1e-8)
    assert (result.n, result.n_clusters) == (300, 10)


def test_logit_recovers_the_known_slope_sign_and_size() -> None:
    y, predictors, clusters = _logit_data(seed=21)
    slope = StatsmodelsClusteredRegression().fit_logit(y, predictors, clusters).term("x")

    assert slope is not None
    assert slope.coefficient == pytest.approx(1.2, abs=0.35)
    assert slope.p_value < 0.001


def test_logit_perfect_separation_is_marked_without_raising() -> None:
    x = [float(v) for v in range(10)] + [float(v) + 20 for v in range(10)]
    y = [0.0] * 10 + [1.0] * 10
    clusters = ["a", "b", "c", "d", "e"] * 4

    result = StatsmodelsClusteredRegression().fit_logit(y, {"x": x}, clusters)

    assert result.status == "separation"
    assert result.terms == ()
    assert result.n == 20


def test_logit_single_class_response_is_marked_as_separation() -> None:
    result = StatsmodelsClusteredRegression().fit_logit(
        [1.0] * 6, {"x": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]}, list("aabbcc")
    )

    assert result.status == "separation"


def test_logit_single_cluster_is_marked() -> None:
    y, predictors, _ = _logit_data()
    result = StatsmodelsClusteredRegression().fit_logit(y, predictors, ["only"] * len(y))

    assert result.status == "single_cluster"


def test_logit_rejects_a_response_that_is_not_binary() -> None:
    with pytest.raises(ContractViolation):
        StatsmodelsClusteredRegression().fit_logit(
            [0.0, 1.0, 2.0, 1.0], {"x": [1.0, 2.0, 3.0, 4.0]}, list("aabb")
        )


def test_regression_fit_term_lookup_returns_none_for_unknown_name() -> None:
    fit = RegressionFit("ols", "single_cluster", (), None, 3, 1)

    assert fit.term("x") is None
    assert not fit.ok
