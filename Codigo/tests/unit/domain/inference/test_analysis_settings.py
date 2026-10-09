import math

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.inference.analysis_settings import AnalysisSettings


def test_defaults_follow_the_protocol() -> None:
    settings = AnalysisSettings()

    assert settings.bootstrap_replicates == 2000
    assert settings.reliability_min == 0.5
    assert settings.mde_target == 0.15
    assert settings.min_prs_per_unit == 3
    assert settings.growth_clip_percentiles == (1.0, 99.0)


@pytest.mark.parametrize("value", [0, -5, True])
def test_bootstrap_replicates_must_be_a_positive_integer(value: int) -> None:
    with pytest.raises(ContractViolation, match=r"analysis\.bootstrap_replicates"):
        AnalysisSettings(bootstrap_replicates=value)


@pytest.mark.parametrize("value", [0.0, -0.1, 1.5, math.nan, math.inf])
def test_reliability_min_must_be_in_the_unit_interval(value: float) -> None:
    with pytest.raises(ContractViolation, match=r"analysis\.reliability_min"):
        AnalysisSettings(reliability_min=value)


@pytest.mark.parametrize("value", [0.0, 1.0, -0.2, math.nan])
def test_mde_target_must_be_strictly_between_zero_and_one(value: float) -> None:
    with pytest.raises(ContractViolation, match=r"analysis\.mde_target"):
        AnalysisSettings(mde_target=value)


@pytest.mark.parametrize("value", [0, -1, True])
def test_min_prs_per_unit_must_be_a_positive_integer(value: int) -> None:
    with pytest.raises(ContractViolation, match=r"analysis\.min_prs_per_unit"):
        AnalysisSettings(min_prs_per_unit=value)


@pytest.mark.parametrize(
    "value",
    [(99.0, 1.0), (5.0, 5.0), (-1.0, 99.0), (1.0, 101.0), (math.nan, 99.0), (1.0, math.inf)],
)
def test_growth_clip_percentiles_must_be_an_increasing_pair_inside_zero_and_one_hundred(
    value: tuple[float, float],
) -> None:
    with pytest.raises(ContractViolation, match=r"analysis\.growth_clip_percentiles"):
        AnalysisSettings(growth_clip_percentiles=value)


def test_the_clip_bounds_may_touch_zero_and_one_hundred() -> None:
    assert AnalysisSettings(growth_clip_percentiles=(0.0, 100.0)).growth_clip_percentiles == (
        0.0,
        100.0,
    )
