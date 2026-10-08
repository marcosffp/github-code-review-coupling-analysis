import numpy
import pandas
import pytest
from scipy import stats
from statsmodels.regression.mixed_linear_model import MixedLM

from revarq.adapters.analysis.analysis_statistics import AnalysisStatistics
from revarq.adapters.analysis.scipy_statistics import ScipyStatistics
from revarq.adapters.analysis.statsmodels_mixed import StatsmodelsMixedModels
from revarq.domain.errors import ContractViolation
from revarq.ports.mixed_models import MixedModels

_Data = tuple[list[float], list[float], list[str], list[str]]


def _nested_data(seed: int = 3, repos: int = 10, modules: int = 4, prs: int = 5) -> _Data:
    rng = numpy.random.default_rng(seed)
    y: list[float] = []
    x: list[float] = []
    repo_labels: list[str] = []
    module_labels: list[str] = []
    for repo in range(repos):
        repo_shift = rng.normal(scale=1.0)
        for module in range(modules):
            module_shift = rng.normal(scale=0.7)
            for _ in range(prs):
                value = rng.normal()
                x.append(value)
                y.append(1 + 2 * value + repo_shift + module_shift + rng.normal(scale=0.5))
                repo_labels.append(f"repo{repo:02d}")
                module_labels.append(f"module{module}")
    return y, x, repo_labels, module_labels


def test_random_intercept_matches_statsmodels() -> None:
    y, x, repos, _ = _nested_data()
    result = StatsmodelsMixedModels().fit_mixed(y, {"x": x}, repos)

    frame = pandas.DataFrame({"y": y, "x": x, "g": repos})
    direct = MixedLM.from_formula("y ~ x", frame, groups="g").fit(reml=True)

    assert result.usable
    assert result.method == "reml"
    assert [term.name for term in result.terms] == ["intercept", "x"]
    assert [term.coefficient for term in result.terms] == pytest.approx(
        list(direct.fe_params), abs=1e-6
    )
    assert [term.std_error for term in result.terms] == pytest.approx(list(direct.bse_fe), abs=1e-6)
    assert result.group_variance == pytest.approx(float(direct.cov_re.iloc[0, 0]), abs=1e-6)
    assert result.residual_variance == pytest.approx(direct.scale, abs=1e-6)
    assert result.nested_variance is None
    assert (result.n, result.n_groups, result.n_nested_groups) == (200, 10, 0)


def test_nested_random_intercept_matches_variance_component_model() -> None:
    y, x, repos, modules = _nested_data()
    result = StatsmodelsMixedModels().fit_mixed(y, {"x": x}, repos, modules)

    frame = pandas.DataFrame(
        {"y": y, "x": x, "g": repos, "m": [f"{r}/{m}" for r, m in zip(repos, modules, strict=True)]}
    )
    direct = MixedLM.from_formula(
        "y ~ x", frame, groups="g", re_formula="1", vc_formula={"m": "0 + C(m)"}
    ).fit(reml=True)

    assert result.status == "ok"
    assert result.term("x") is not None
    assert [term.coefficient for term in result.terms] == pytest.approx(
        list(direct.fe_params), abs=2e-3
    )
    assert result.group_variance == pytest.approx(float(direct.cov_re.iloc[0, 0]), abs=2e-2)
    assert result.nested_variance == pytest.approx(float(direct.vcomp[0]), abs=2e-2)
    assert result.residual_variance == pytest.approx(direct.scale, abs=1e-4)
    assert result.n_nested_groups == 40
    slope = result.term("x")
    assert slope is not None
    assert slope.coefficient == pytest.approx(2.0, abs=0.1)
    assert slope.ci_low < 2.0 < slope.ci_high


def test_same_module_label_in_different_repositories_is_a_different_unit() -> None:
    y, x, repos, modules = _nested_data()

    result = StatsmodelsMixedModels().fit_mixed(y, {"x": x}, repos, modules)

    assert result.n_nested_groups == len(set(zip(repos, modules, strict=True)))


def test_groups_of_size_one_are_accepted() -> None:
    y, x, repos, _ = _nested_data(repos=6, modules=1, prs=4)
    y += [3.0, 4.0]
    x += [0.5, 1.5]
    repos += ["lonely1", "lonely2"]

    result = StatsmodelsMixedModels().fit_mixed(y, {"x": x}, repos)

    assert result.usable
    assert result.n_groups == 8


def test_single_group_is_marked_without_raising() -> None:
    result = StatsmodelsMixedModels().fit_mixed(
        [1.0, 2.0, 3.0, 5.0], {"x": [1.0, 2.0, 3.0, 4.0]}, ["a"] * 4
    )

    assert result.status == "single_group"
    assert result.terms == ()
    assert not result.usable


def test_too_few_observations_are_marked_insufficient() -> None:
    result = StatsmodelsMixedModels().fit_mixed([1.0, 2.0], {"x": [1.0, 2.0]}, ["a", "b"])

    assert result.status == "insufficient_data"


def test_variance_at_the_boundary_is_marked_singular_but_keeps_estimates() -> None:
    rng = numpy.random.default_rng(0)
    x = list(rng.normal(size=60))
    y = [1.0 + 2.0 * value + rng.normal(scale=0.5) for value in x]
    groups = [f"g{index % 4}" for index in range(60)]

    result = StatsmodelsMixedModels().fit_mixed(y, {"x": x}, groups)

    assert result.status == "singular"
    assert result.singular
    assert result.usable
    assert result.group_variance == pytest.approx(0.0, abs=2e-2)
    slope = result.term("x")
    assert slope is not None
    assert slope.coefficient == pytest.approx(2.0, abs=0.2)


def test_failure_to_converge_is_marked_without_raising(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Unconverged:
        converged = False

    def failing_fit(self: object, **_: object) -> _Unconverged:
        return _Unconverged()

    monkeypatch.setattr(MixedLM, "fit", failing_fit)
    y, x, repos, _ = _nested_data()

    result = StatsmodelsMixedModels().fit_mixed(y, {"x": x}, repos)

    assert result.status == "not_converged"
    assert result.terms == ()


def test_numerical_error_during_fit_is_marked_not_converged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def exploding_fit(self: object, **_: object) -> None:
        raise numpy.linalg.LinAlgError("singular matrix")

    monkeypatch.setattr(MixedLM, "fit", exploding_fit)
    y, x, repos, _ = _nested_data()

    assert StatsmodelsMixedModels().fit_mixed(y, {"x": x}, repos).status == "not_converged"


def test_malformed_inputs_raise_contract_violation() -> None:
    with pytest.raises(ContractViolation):
        StatsmodelsMixedModels().fit_mixed([1.0, 2.0, 3.0], {"x": [1.0, 2.0, 3.0]}, ["a", "b"])
    with pytest.raises(ContractViolation):
        StatsmodelsMixedModels().fit_mixed(
            [1.0, 2.0, 3.0], {"x": [1.0, 2.0, 3.0]}, ["a", "b", "c"], ["m"]
        )


def _trend_data(quadratic: float, seed: int = 4) -> tuple[list[float], list[float], list[str]]:
    rng = numpy.random.default_rng(seed)
    y: list[float] = []
    t: list[float] = []
    groups: list[str] = []
    for repo in range(15):
        shift = rng.normal(scale=1.0)
        for point in range(10):
            time = float(point)
            y.append(2 + 0.5 * time + quadratic * (time - 4.5) ** 2 + shift + rng.normal(scale=0.4))
            t.append(time)
            groups.append(f"repo{repo}")
    return y, t, groups


def test_true_quadratic_trend_is_preferred_and_matches_statsmodels() -> None:
    y, t, groups = _trend_data(quadratic=0.15)
    result = StatsmodelsMixedModels().compare_trend_models(y, t, groups)

    centered = numpy.asarray(t) - numpy.mean(t)
    frame = pandas.DataFrame({"y": y, "t": centered, "t2": centered**2, "g": groups})
    linear = MixedLM.from_formula("y ~ t", frame, groups="g").fit(reml=False)
    quadratic = MixedLM.from_formula("y ~ t + t2", frame, groups="g").fit(reml=False)
    statistic = 2 * (quadratic.llf - linear.llf)

    assert result.comparable
    assert result.lrt_statistic == pytest.approx(statistic, abs=1e-4)
    assert result.lrt_p_value == pytest.approx(stats.chi2.sf(statistic, df=1), abs=1e-8)
    assert result.linear.aic == pytest.approx(linear.aic, abs=1e-4)
    assert result.quadratic.bic == pytest.approx(quadratic.bic, abs=1e-4)
    assert result.linear.method == "ml"
    assert (result.preferred_by_lrt, result.preferred_by_aic, result.preferred_by_bic) == (
        "quadratic",
        "quadratic",
        "quadratic",
    )


def test_true_linear_trend_keeps_the_linear_model() -> None:
    y, t, groups = _trend_data(quadratic=0.0)
    result = StatsmodelsMixedModels().compare_trend_models(y, t, groups)

    assert result.preferred_by_lrt == "linear"
    assert result.preferred_by_bic == "linear"
    assert result.lrt_p_value is not None
    assert result.lrt_p_value > 0.05


def test_trend_comparison_with_a_single_group_is_not_comparable() -> None:
    result = StatsmodelsMixedModels().compare_trend_models(
        [1.0, 2.0, 3.0, 5.0, 8.0], [0.0, 1.0, 2.0, 3.0, 4.0], ["a"] * 5
    )

    assert not result.comparable
    assert result.linear.status == "single_group"
    assert result.lrt_p_value is None
    assert result.preferred_by_aic is None


def test_trend_by_group_orders_by_time_and_reuses_mann_kendall() -> None:
    y = [5.0, 1.0, 3.0, 2.0, 4.0, 9.0, 8.0, 7.0, 6.0, 5.0]
    t = [4.0, 0.0, 2.0, 1.0, 3.0, 0.0, 1.0, 2.0, 3.0, 4.0]
    groups = ["up"] * 5 + ["down"] * 5

    trends = StatsmodelsMixedModels().trend_by_group(y, t, groups)

    assert trends["up"] == ScipyStatistics().trend([1.0, 2.0, 3.0, 4.0, 5.0])
    assert trends["down"].direction in {"decreasing", "none"}
    assert trends["down"].tau == pytest.approx(-1.0)


def test_trend_by_group_ignores_missing_values() -> None:
    trends = StatsmodelsMixedModels().trend_by_group(
        [1.0, None, 3.0, 4.0, 5.0, 6.0], [0, 1, 2, 3, 4, 5], ["a"] * 6
    )

    assert trends["a"].n == 5


def test_facade_exposes_the_mixed_models_port() -> None:
    model: MixedModels = AnalysisStatistics()
    y, x, repos, _ = _nested_data(repos=5, modules=1, prs=6)

    assert model.fit_mixed(y, {"x": x}, repos).usable
