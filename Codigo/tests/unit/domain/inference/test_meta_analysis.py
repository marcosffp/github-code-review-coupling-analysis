import math

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.inference.meta_analysis import pool_correlations


def test_homogeneous_studies_give_the_fixed_effect_with_zero_tau() -> None:
    result = pool_correlations([0.3, 0.3, 0.3], [23, 23, 23])

    assert result is not None
    assert result.rho == pytest.approx(0.3)
    assert (result.tau2, result.i2) == (0.0, 0.0)
    # erro padrão = 1 / sqrt(3 * 20); IC de 95% no z de Fisher
    margin = 1.959964 / math.sqrt(60)
    assert result.ci_low == pytest.approx(math.tanh(math.atanh(0.3) - margin))
    assert result.ci_high == pytest.approx(math.tanh(math.atanh(0.3) + margin))
    assert result.p_value < 0.05


def test_heterogeneity_raises_tau_and_widens_the_interval() -> None:
    same = pool_correlations([0.3, 0.3, 0.3], [33, 33, 33])
    mixed = pool_correlations([0.7, 0.0, -0.4], [33, 33, 33])

    assert same is not None
    assert mixed is not None
    assert mixed.tau2 > 0
    assert 0 < mixed.i2 <= 1
    assert (mixed.ci_high - mixed.ci_low) > (same.ci_high - same.ci_low)


def test_larger_studies_weigh_more() -> None:
    result = pool_correlations([0.6, 0.0], [203, 13])

    assert result is not None
    assert result.rho > 0.3


def test_fewer_than_two_usable_studies_cannot_be_pooled() -> None:
    assert pool_correlations([0.4], [30]) is None
    assert pool_correlations([0.4, 0.2], [30, 3]) is None  # n = 3 não tem variância


def test_mismatched_lengths_are_refused() -> None:
    with pytest.raises(ContractViolation):
        pool_correlations([0.1], [10, 10])
