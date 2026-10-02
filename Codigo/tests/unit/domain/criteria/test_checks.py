import math

import pytest

from revarq.domain.criteria._checks import (
    Check,
    at_least,
    at_least_ratio,
    at_most,
    below_ratio,
    combine,
)
from revarq.domain.errors import ContractViolation


def test_at_least_passes_at_the_threshold() -> None:
    assert at_least("stars", 10, 10) == Check(True, "stars=10 >= 10")


def test_at_least_fails_below_the_threshold() -> None:
    assert at_least("stars", 9, 10) == Check(False, "stars=9 < 10")


@pytest.mark.parametrize("value", [-1, math.nan, math.inf])
def test_at_least_rejects_invalid_measurements(value: float) -> None:
    with pytest.raises(ContractViolation):
        at_least("stars", value, 10)


def test_at_most_passes_at_the_threshold_and_fails_above() -> None:
    assert at_most("days", 180, 180) == Check(True, "days=180 <= 180")
    assert at_most("days", 181, 180) == Check(False, "days=181 > 180")


@pytest.mark.parametrize("value", [-1, math.nan, math.inf])
def test_at_most_rejects_invalid_measurements(value: float) -> None:
    with pytest.raises(ContractViolation):
        at_most("days", value, 180)


def test_at_least_ratio_checks_the_unit_interval() -> None:
    assert at_least_ratio("ratio", 0.5, 0.5).passed is True
    assert at_least_ratio("ratio", 0.4, 0.5) == Check(False, "ratio=0.4 < 0.5")
    for invalid in (-0.1, 1.1, math.nan):
        with pytest.raises(ContractViolation):
            at_least_ratio("ratio", invalid, 0.5)


def test_below_ratio_is_strict() -> None:
    assert below_ratio("bots", 0.49, 0.5) == Check(True, "bots=0.49 < 0.5")
    assert below_ratio("bots", 0.5, 0.5) == Check(False, "bots=0.5 >= 0.5")
    for invalid in (-0.1, 1.1, math.nan):
        with pytest.raises(ContractViolation):
            below_ratio("bots", invalid, 0.5)


def test_combine_fails_listing_only_the_failed_checks() -> None:
    result = combine("CX", [Check(True, "a"), Check(False, "b"), Check(False, "c")])

    assert (result.code, result.passed, result.detail) == ("CX", False, "b; c")


def test_combine_passes_listing_every_check() -> None:
    result = combine("CX", [Check(True, "a"), Check(True, "b")])

    assert (result.passed, result.detail) == (True, "a; b")


def test_combine_rejects_an_empty_list_of_checks() -> None:
    with pytest.raises(ContractViolation, match="at least one check"):
        combine("CX", [])
