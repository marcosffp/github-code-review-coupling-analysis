import math
from collections.abc import Sequence

import numpy
import pytest
from scipy import stats

from revarq.adapters.analysis.analysis_statistics import AnalysisStatistics
from revarq.adapters.analysis.cluster_bootstrap import NumpyClusterBootstrap
from revarq.adapters.analysis.power_analysis import PowerAnalysis
from revarq.domain.errors import ContractViolation
from revarq.ports.cluster_resampling import ClusterBootstrap, StatisticalPower


def _mean(rows: Sequence[float]) -> float:
    return sum(rows) / len(rows)


def _cluster_data(seed: int = 1, clusters: int = 40, rows: int = 5) -> dict[str, list[float]]:
    rng = numpy.random.default_rng(seed)
    return {
        f"repo{index}": list(rng.normal(loc=rng.normal(), size=rows)) for index in range(clusters)
    }


def test_bootstrap_of_the_mean_matches_the_analytic_standard_error() -> None:
    # Com clusters do mesmo tamanho, o erro do bootstrap de clusters da média é
    # sqrt(sum (m_i - m)^2) / G, o desvio populacional das médias sobre raiz de G.
    data = _cluster_data()
    means = numpy.asarray([_mean(rows) for rows in data.values()])
    expected_std = float(means.std(ddof=0) / math.sqrt(len(means)))

    result = NumpyClusterBootstrap().bootstrap_clusters(data, _mean, n=2000, seed=42)

    assert result.ok
    assert result.estimate == pytest.approx(float(means.mean()), abs=1e-12)
    assert result.std == pytest.approx(expected_std, rel=0.06)
    assert result.ci_low is not None
    assert result.ci_high is not None
    assert result.estimate is not None
    assert result.ci_low < result.estimate < result.ci_high
    assert (result.ci_high - result.ci_low) == pytest.approx(2 * 1.96 * expected_std, rel=0.12)
    assert (result.n_resamples, result.n_valid, result.n_clusters, result.seed) == (
        2000,
        2000,
        40,
        42,
    )


def test_bootstrap_is_reproducible_for_a_seed_and_differs_for_another() -> None:
    data = _cluster_data()
    bootstrap = NumpyClusterBootstrap()

    first = bootstrap.bootstrap_clusters(data, _mean, n=300, seed=7)
    again = bootstrap.bootstrap_clusters(data, _mean, n=300, seed=7)
    other = bootstrap.bootstrap_clusters(data, _mean, n=300, seed=8)

    assert first == again
    assert first.ci_low != other.ci_low


def test_bootstrap_resamples_whole_repositories() -> None:
    sizes_seen: set[int] = set()

    def record_size(rows: Sequence[float]) -> float:
        sizes_seen.add(len(rows))
        return float(len(rows))

    data = {"small": [1.0], "big": [1.0, 2.0, 3.0, 4.0]}
    NumpyClusterBootstrap().bootstrap_clusters(data, record_size, n=200, seed=1)

    # Dois repositórios sorteados: 1+1, 1+4 ou 4+4 linhas, nunca um repositório partido.
    assert sizes_seen == {2, 5, 8}


def test_bootstrap_default_is_two_thousand_resamples_with_seed_42() -> None:
    result = NumpyClusterBootstrap().bootstrap_clusters(_cluster_data(clusters=6), _mean)

    assert (result.n_resamples, result.seed) == (2000, 42)


def test_bootstrap_with_a_single_repository_is_marked_without_raising() -> None:
    result = NumpyClusterBootstrap().bootstrap_clusters({"only": [1.0, 2.0]}, _mean)

    assert result.status == "single_cluster"
    assert result.ci_low is None
    assert result.n_clusters == 1


def test_bootstrap_discards_resamples_where_the_statistic_does_not_exist() -> None:
    def fragile(rows: Sequence[float]) -> float | None:
        return None if sum(rows) < 9 else _mean(rows)

    data = {"a": [1.0], "b": [5.0], "c": [5.0], "d": [5.0]}
    result = NumpyClusterBootstrap().bootstrap_clusters(data, fragile, n=400, seed=3)

    assert result.status == "ok"
    assert 0 < result.n_valid < 400


def test_bootstrap_is_unstable_when_most_resamples_fail() -> None:
    def raises(rows: Sequence[float]) -> float:
        raise ContractViolation("always fails")

    result = NumpyClusterBootstrap().bootstrap_clusters(
        {"a": [1.0], "b": [2.0]}, raises, n=50, seed=1
    )

    assert result.status == "unstable"
    assert result.n_valid == 0
    assert result.std is None


def test_bootstrap_rejects_a_non_positive_resample_count() -> None:
    with pytest.raises(ContractViolation):
        NumpyClusterBootstrap().bootstrap_clusters({"a": [1.0], "b": [2.0]}, _mean, n=0)


def test_minimum_detectable_rho_matches_the_closed_form() -> None:
    # rho = tanh((z_{1-alpha/2} + z_power) / sqrt(n - 3)).
    for n, power in ((85, 0.8), (85, 0.9), (400, 0.8), (1000, 0.9)):
        z = stats.norm.ppf(0.975) + stats.norm.ppf(power)
        expected = math.tanh(z / math.sqrt(n - 3))
        assert PowerAnalysis().minimum_detectable_rho(n, power) == pytest.approx(expected, abs=1e-6)


def test_minimum_detectable_rho_has_a_textbook_value() -> None:
    # n = 85, poder 80%, alfa 5%: rho de cerca de 0,30 (Cohen, efeito médio).
    assert PowerAnalysis().minimum_detectable_rho(85, 0.8) == pytest.approx(0.30, abs=0.005)


def test_minimum_detectable_rho_shrinks_with_n_and_grows_with_power() -> None:
    power = PowerAnalysis()
    assert power.minimum_detectable_rho(500, 0.8) < power.minimum_detectable_rho(100, 0.8)  # type: ignore[operator]
    assert power.minimum_detectable_rho(100, 0.9) > power.minimum_detectable_rho(100, 0.8)  # type: ignore[operator]


def test_minimum_detectable_rho_is_undefined_without_enough_observations() -> None:
    assert PowerAnalysis().minimum_detectable_rho(3, 0.8) is None
    assert PowerAnalysis().minimum_detectable_rho(0, 0.8) is None


def test_minimum_detectable_rho_rejects_an_invalid_power() -> None:
    with pytest.raises(ContractViolation):
        PowerAnalysis().minimum_detectable_rho(100, 1.0)
    with pytest.raises(ContractViolation):
        PowerAnalysis().minimum_detectable_rho(100, 0.8, alpha=0.0)


def test_kish_with_equal_sizes_is_the_number_of_clusters() -> None:
    assert PowerAnalysis().kish_effective_n([10, 10, 10, 10]) == pytest.approx(4.0)


def test_kish_with_unequal_sizes_matches_the_formula() -> None:
    # (1 + 2 + 3 + 14)^2 / (1 + 4 + 9 + 196) = 400 / 210.
    assert PowerAnalysis().kish_effective_n([1, 2, 3, 14]) == pytest.approx(400 / 210)


def test_kish_ignores_empty_clusters_and_handles_no_data() -> None:
    assert PowerAnalysis().kish_effective_n([5, 0, 5]) == pytest.approx(2.0)
    assert PowerAnalysis().kish_effective_n([]) == 0.0


def test_conservative_effective_n_counts_non_empty_repositories() -> None:
    assert PowerAnalysis().conservative_effective_n([10, 0, 3, 1]) == 3


def test_kish_rejects_negative_sizes() -> None:
    with pytest.raises(ContractViolation):
        PowerAnalysis().kish_effective_n([3, -1])


def test_attenuation_correction_divides_by_the_root_of_the_reliability() -> None:
    assert PowerAnalysis().attenuation_corrected(0.2, 0.64) == pytest.approx(0.25)
    assert PowerAnalysis().attenuation_corrected(-0.2, 1.0) == pytest.approx(-0.2)
    assert PowerAnalysis().attenuation_corrected(0.2, 0.0) is None
    assert PowerAnalysis().attenuation_corrected(0.2, -0.3) is None


def test_ci_excludes_requires_the_whole_interval_inside_the_threshold() -> None:
    power = PowerAnalysis()
    assert power.ci_excludes(-0.10, 0.12, 0.30)
    assert not power.ci_excludes(-0.10, 0.31, 0.30)
    assert not power.ci_excludes(-0.35, 0.05, 0.30)
    assert not power.ci_excludes(0.30, 0.40, 0.30)


def test_ci_excludes_on_the_construct_scale_is_stricter() -> None:
    power = PowerAnalysis()
    low, high = -0.18, 0.20
    corrected = (
        power.attenuation_corrected(low, 0.5),
        power.attenuation_corrected(high, 0.5),
    )
    assert power.ci_excludes(low, high, 0.30)
    assert corrected[0] is not None
    assert corrected[1] is not None
    assert not power.ci_excludes(corrected[0], corrected[1], 0.25)


def _units(
    seed: int, unit_effect: float, noise: float, repos: int = 6, per_repo: int = 40
) -> tuple[list[list[float]], list[str]]:
    rng = numpy.random.default_rng(seed)
    units: list[list[float]] = []
    groups: list[str] = []
    for repo in range(repos):
        offset = rng.normal(scale=5.0)
        for _ in range(per_repo):
            level = rng.normal(scale=unit_effect)
            units.append([offset + level + rng.normal(scale=noise) for _ in range(6)])
            groups.append(f"repo{repo}")
    return units, groups


def test_reliability_is_one_when_units_have_no_internal_noise() -> None:
    units, groups = _units(1, unit_effect=1.0, noise=0.0)
    result = PowerAnalysis().split_half_reliability(units, groups)

    assert result.ok
    assert result.split_half_r == pytest.approx(1.0, abs=1e-9)
    assert result.spearman_brown == pytest.approx(1.0, abs=1e-9)


def test_reliability_is_near_zero_for_pure_noise() -> None:
    units, groups = _units(2, unit_effect=0.0, noise=1.0, per_repo=100)
    result = PowerAnalysis().split_half_reliability(units, groups)

    assert result.split_half_r == pytest.approx(0.0, abs=0.1)


def test_reliability_matches_the_expected_value_for_a_known_signal() -> None:
    # Meia-média: var = s_u^2 + s_e^2 / 3 (6 PRs, metades de 3). r = s_u^2 / (s_u^2 + s_e^2/3).
    # Com s_u = 1 e s_e = 1: r = 1 / (1 + 1/3) = 0,75; Spearman-Brown: 2r/(1+r) = 6/7.
    units, groups = _units(3, unit_effect=1.0, noise=1.0, repos=8, per_repo=150)
    result = PowerAnalysis().split_half_reliability(units, groups)

    assert result.split_half_r == pytest.approx(0.75, abs=0.04)
    assert result.spearman_brown == pytest.approx(6 / 7, abs=0.03)
    assert (result.n_units, result.n_groups) == (1200, 8)


def test_reliability_is_computed_within_the_repository() -> None:
    # Somar um deslocamento diferente por repositório não muda nada: a correlação é intra-repo.
    units, groups = _units(4, unit_effect=1.0, noise=1.0)
    shifted = [
        [value + 100 * int(group[-1]) for value in unit]
        for unit, group in zip(units, groups, strict=True)
    ]
    power = PowerAnalysis()

    base = power.split_half_reliability(units, groups)
    moved = power.split_half_reliability(shifted, groups)

    assert moved.split_half_r == pytest.approx(base.split_half_r, abs=1e-9)


def test_reliability_is_reproducible_for_a_seed() -> None:
    units, groups = _units(5, unit_effect=1.0, noise=1.0)
    power = PowerAnalysis()

    assert power.split_half_reliability(units, groups, seed=9) == power.split_half_reliability(
        units, groups, seed=9
    )


def test_reliability_skips_units_with_one_pull_request_and_lonely_repositories() -> None:
    units = [[1.0], [2.0, 3.0], [4.0, 5.0]]
    result = PowerAnalysis().split_half_reliability(units, ["a", "a", "b"])

    assert result.status == "insufficient_units"
    assert result.split_half_r is None
    assert result.n_units == 0


def test_reliability_with_constant_scores_is_insufficient() -> None:
    units = [[1.0, 1.0]] * 6
    result = PowerAnalysis().split_half_reliability(units, ["a", "a", "a", "b", "b", "b"])

    assert result.status == "insufficient_units"


def test_reliability_rejects_misaligned_inputs() -> None:
    with pytest.raises(ContractViolation):
        PowerAnalysis().split_half_reliability([[1.0, 2.0]], ["a", "b"])


def test_facade_exposes_the_resampling_and_power_ports() -> None:
    bootstrap: ClusterBootstrap = AnalysisStatistics()
    power: StatisticalPower = AnalysisStatistics()

    assert bootstrap.bootstrap_clusters(_cluster_data(clusters=5), _mean, n=20).ok
    assert power.kish_effective_n([2, 2]) == pytest.approx(2.0)
    assert power.minimum_detectable_rho(103, 0.8) is not None
    assert power.conservative_effective_n([1, 2]) == 2
    assert power.attenuation_corrected(0.1, 0.25) == pytest.approx(0.2)
    assert power.ci_excludes(-0.1, 0.1, 0.3)
    assert power.split_half_reliability([[1.0, 2.0, 3.0, 5.0]] * 2, ["a", "a"]).n_units == 2
