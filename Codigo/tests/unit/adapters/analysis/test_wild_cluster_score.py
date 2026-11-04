import random

import pytest

from revarq.adapters.analysis.statsmodels_clustered import StatsmodelsClusteredRegression
from revarq.domain.errors import ContractViolation


def _data(
    effect: float, groups: int = 12, per_group: int = 40, seed: int = 3
) -> tuple[list[float], dict[str, list[float | str]], list[str]]:
    rng = random.Random(seed)
    y: list[float] = []
    x: list[float | str] = []
    clusters: list[str] = []
    for g in range(groups):
        shift = rng.uniform(-0.5, 0.5)  # intercepto próprio de cada repositório
        for _ in range(per_group):
            value = rng.uniform(-1, 1)
            logit = shift + effect * value
            probability = 1 / (1 + 2.718281828 ** (-logit))
            y.append(1.0 if rng.random() < probability else 0.0)
            x.append(value)
            clusters.append(f"r{g}")
    return y, {"x": x}, clusters


def test_a_real_effect_gives_a_small_p_and_no_effect_a_large_one() -> None:
    model = StatsmodelsClusteredRegression()
    strong = model.wild_cluster_score_pvalue(*_data(-2.5), "x", 999, 42)
    null = model.wild_cluster_score_pvalue(*_data(0.0), "x", 999, 42)

    assert strong is not None
    assert strong < 0.05
    assert null is not None
    assert null > 0.05


def test_the_p_is_reproducible_for_the_same_seed_and_bounded_by_the_resolution() -> None:
    model = StatsmodelsClusteredRegression()
    first = model.wild_cluster_score_pvalue(*_data(-1.0), "x", 199, 7)
    again = model.wild_cluster_score_pvalue(*_data(-1.0), "x", 199, 7)

    assert first == again
    assert first is not None
    assert first >= 1 / 200  # nunca zero: conta a própria amostra observada


def test_an_unknown_term_or_a_constant_response_gives_none() -> None:
    model = StatsmodelsClusteredRegression()
    y, predictors, clusters = _data(-1.0)

    assert model.wild_cluster_score_pvalue(y, predictors, clusters, "missing", 99, 1) is None
    assert model.wild_cluster_score_pvalue([1.0] * len(y), predictors, clusters, "x", 99, 1) is None


def test_the_response_must_be_binary() -> None:
    _, predictors, clusters = _data(0.0, groups=3, per_group=5)

    with pytest.raises(ContractViolation):
        StatsmodelsClusteredRegression().wild_cluster_score_pvalue(
            [0.5] * len(clusters), predictors, clusters, "x", 9, 1
        )
