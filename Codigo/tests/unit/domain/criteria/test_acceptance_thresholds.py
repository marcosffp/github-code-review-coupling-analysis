import math
from typing import Any

import pytest

from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.errors import ContractViolation

_ZERO_ALLOWED_COUNTS = [
    "min_stars",
    "min_merged_prs_total",
    "min_merged_prs_24m",
    "min_stable_releases",
    "min_distinct_reviewers",
    "min_eligible_prs",
    "min_prs_per_window",
    "min_modules",
]
_AT_LEAST_ONE_COUNTS = ["active_months", "window_count"]
_COUNT_FIELDS = [*_ZERO_ALLOWED_COUNTS, *_AT_LEAST_ONE_COUNTS]
_ZERO_ALLOWED_RATIOS = ["min_reviewed_ratio", "min_merged_at_ratio"]
_RATIO_FIELDS = [*_ZERO_ALLOWED_RATIOS, "max_bot_ratio"]


def _build(field: str, value: Any) -> AcceptanceThresholds:
    overrides: dict[str, Any] = {field: value}
    return AcceptanceThresholds(**overrides)


def test_defaults_match_the_pilot_plan() -> None:
    thresholds = AcceptanceThresholds()

    assert thresholds.min_stars == 1000
    assert thresholds.min_merged_prs_total == 500
    assert thresholds.active_months == 6
    assert thresholds.min_merged_prs_24m == 100
    assert thresholds.min_stable_releases == 6
    assert thresholds.min_distinct_reviewers == 5
    assert thresholds.min_reviewed_ratio == 0.5
    assert thresholds.max_bot_ratio == 0.5
    assert thresholds.min_eligible_prs == 20
    assert thresholds.min_prs_per_window == 2
    assert thresholds.min_merged_at_ratio == 0.8
    assert thresholds.min_modules == 5
    assert thresholds.window_count == 5


@pytest.mark.parametrize("field", _RATIO_FIELDS)
@pytest.mark.parametrize("value", [-0.01, 1.01, math.nan, math.inf])
def test_rejects_ratio_outside_unit_interval(field: str, value: float) -> None:
    with pytest.raises(ContractViolation):
        _build(field, value)


@pytest.mark.parametrize("field", _ZERO_ALLOWED_RATIOS)
@pytest.mark.parametrize("value", [0.0, 1.0])
def test_accepts_ratio_bounds(field: str, value: float) -> None:
    assert getattr(_build(field, value), field) == value


def test_max_bot_ratio_accepts_one_but_not_zero() -> None:
    assert _build("max_bot_ratio", 1.0).max_bot_ratio == 1.0
    with pytest.raises(ContractViolation):
        _build("max_bot_ratio", 0.0)


@pytest.mark.parametrize("field", _COUNT_FIELDS)
def test_rejects_negative_count(field: str) -> None:
    with pytest.raises(ContractViolation):
        _build(field, -1)


@pytest.mark.parametrize("field", _ZERO_ALLOWED_COUNTS)
def test_accepts_zero_count(field: str) -> None:
    assert getattr(_build(field, 0), field) == 0


@pytest.mark.parametrize("field", _AT_LEAST_ONE_COUNTS)
def test_active_months_and_window_count_need_at_least_one(field: str) -> None:
    assert getattr(_build(field, 1), field) == 1
    with pytest.raises(ContractViolation):
        _build(field, 0)


@pytest.mark.parametrize("field", _COUNT_FIELDS)
@pytest.mark.parametrize("value", [True, False])
def test_rejects_bool_counts(field: str, value: bool) -> None:
    with pytest.raises(ContractViolation):
        _build(field, value)
