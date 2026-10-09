import warnings

import numpy
import pytest
from statsmodels.regression.mixed_linear_model import MixedLM

from revarq.adapters.analysis.random_intercept_ml import fit_random_intercept_ml


def _data(seed: int = 3) -> tuple[numpy.ndarray, numpy.ndarray, numpy.ndarray]:
    rng = numpy.random.default_rng(seed)
    groups = numpy.repeat(numpy.arange(8), 10)
    time = numpy.tile(numpy.arange(10, dtype=float) - 4.5, 8)
    effects = rng.normal(0.0, 2.0, 8)[groups]
    y = 3.0 + 0.8 * time + effects + rng.normal(0.0, 1.0, 80)
    design = numpy.column_stack([numpy.ones(80), time])
    return y, design, groups


def test_matches_statsmodels_ml_on_well_conditioned_data() -> None:
    y, design, groups = _data()
    reference = MixedLM(y, design, groups=groups, exog_re=numpy.ones((80, 1)))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        expected = reference.fit(reml=False)

    fitted = fit_random_intercept_ml(y, design, groups)

    assert fitted is not None
    assert fitted.beta == pytest.approx(numpy.asarray(expected.fe_params), abs=1e-4)
    assert fitted.log_likelihood == pytest.approx(float(expected.llf), abs=1e-4)
    assert fitted.group_variance == pytest.approx(
        float(numpy.asarray(expected.cov_re)[0, 0]), rel=1e-3
    )
    assert fitted.residual_variance == pytest.approx(float(expected.scale), rel=1e-3)
    assert numpy.sqrt(numpy.diag(fitted.beta_cov)) == pytest.approx(
        numpy.asarray(expected.bse_fe), rel=1e-3
    )


def test_no_group_effect_puts_the_group_variance_on_the_boundary() -> None:
    rng = numpy.random.default_rng(5)
    groups = numpy.repeat(numpy.arange(6), 12)
    design = numpy.ones((72, 1))
    y = rng.normal(0.0, 1.0, 72)

    fitted = fit_random_intercept_ml(y, design, groups)

    assert fitted is not None
    assert fitted.group_variance < 0.05 * fitted.residual_variance


def test_a_singular_design_returns_none() -> None:
    groups = numpy.repeat(numpy.arange(3), 4)
    time = numpy.tile(numpy.arange(4, dtype=float), 3)
    design = numpy.column_stack([numpy.ones(12), time, 2.0 * time])

    assert fit_random_intercept_ml(numpy.arange(12, dtype=float), design, groups) is None


def test_the_result_does_not_depend_on_the_input_order() -> None:
    y, design, groups = _data()
    order = numpy.random.default_rng(1).permutation(len(y))

    first = fit_random_intercept_ml(y, design, groups)
    second = fit_random_intercept_ml(y[order], design[order], groups[order])

    assert first is not None
    assert second is not None
    assert first.beta == pytest.approx(second.beta, abs=1e-9)
    assert first.log_likelihood == pytest.approx(second.log_likelihood, abs=1e-9)
