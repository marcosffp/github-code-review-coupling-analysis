import numpy
import pytest
import statsmodels.api as sm

from revarq.adapters.analysis.statsmodels_residuals import StatsmodelsResiduals
from revarq.domain.errors import ContractViolation

_TOLERANCE = 1e-9


def test_residuals_match_statsmodels_called_directly() -> None:
    rng = numpy.random.default_rng(42)
    x1 = rng.normal(size=30)
    x2 = rng.normal(size=30)
    group = ["a", "b", "c"] * 10
    kind = ["x", "y"] * 15
    y = 1.0 + 2.0 * x1 - x2 + rng.normal(size=30)

    got = StatsmodelsResiduals().residuals(list(y), [list(x1), list(x2)], [group, kind])

    dummies_group = numpy.array([[g == "b", g == "c"] for g in group], dtype=float)
    dummies_kind = numpy.array([[k == "y"] for k in kind], dtype=float)
    design = numpy.column_stack([numpy.ones(30), x1, x2, dummies_group, dummies_kind])
    expected = sm.OLS(y, design).fit().resid
    assert got == pytest.approx(list(expected), abs=_TOLERANCE)


def test_residuals_are_uncorrelated_with_the_covariate_and_sum_to_zero_per_group() -> None:
    rng = numpy.random.default_rng(7)
    size = rng.normal(size=40)
    group = ["a", "b"] * 20
    y = 3.0 * size + numpy.array([5.0 if g == "a" else -5.0 for g in group]) + rng.normal(size=40)

    got = numpy.array(StatsmodelsResiduals().residuals(list(y), [list(size)], [group]))

    assert abs(numpy.corrcoef(got, size)[0, 1]) < _TOLERANCE
    assert abs(got[::2].sum()) < _TOLERANCE
    assert abs(got[1::2].sum()) < _TOLERANCE


def test_a_single_category_and_a_constant_column_do_not_break_the_fit() -> None:
    got = StatsmodelsResiduals().residuals(
        [1.0, 2.0, 4.0, 5.0], [[1.0, 1.0, 1.0, 1.0], [1.0, 2.0, 3.0, 4.0]], [["x"] * 4]
    )

    # mínimos quadrados em t: Sxy = 7, Sxx = 5, inclinação 1,4; ajustados 0,9; 2,3; 3,7; 5,1
    assert got == pytest.approx([0.1, -0.3, 0.3, -0.1], abs=_TOLERANCE)


def test_empty_input_and_wrong_lengths() -> None:
    assert StatsmodelsResiduals().residuals([], [], []) == []
    with pytest.raises(ContractViolation):
        StatsmodelsResiduals().residuals([1.0, 2.0], [[1.0]], [])
    with pytest.raises(ContractViolation):
        StatsmodelsResiduals().residuals([1.0, 2.0], [], [["a"]])
