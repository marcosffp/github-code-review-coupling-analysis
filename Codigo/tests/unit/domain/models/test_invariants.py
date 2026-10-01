import math

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import (
    require_finite,
    require_non_negative,
    require_unit_interval,
)


@pytest.mark.parametrize("value", [0, 1, 2.5])
def test_require_non_negative_accepts_zero_and_positive(value: float) -> None:
    require_non_negative(value, "count")


@pytest.mark.parametrize("value", [-1, -0.1])
def test_require_non_negative_rejects_negative(value: float) -> None:
    with pytest.raises(ContractViolation, match="count"):
        require_non_negative(value, "count")


@pytest.mark.parametrize("value", [0, 0.5, 1])
def test_require_unit_interval_accepts_bounds_and_inside(value: float) -> None:
    require_unit_interval(value, "ratio")


@pytest.mark.parametrize("value", [-0.1, 1.5])
def test_require_unit_interval_rejects_outside(value: float) -> None:
    with pytest.raises(ContractViolation, match="ratio"):
        require_unit_interval(value, "ratio")


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_require_non_negative_rejects_non_finite(value: float) -> None:
    with pytest.raises(ContractViolation, match="count"):
        require_non_negative(value, "count")


@pytest.mark.parametrize("value", [-2.5, 0, 3])
def test_require_finite_accepts_finite_numbers(value: float) -> None:
    require_finite(value, "delta")


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_require_finite_rejects_non_finite(value: float) -> None:
    with pytest.raises(ContractViolation, match="delta"):
        require_finite(value, "delta")


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_require_unit_interval_rejects_non_finite(value: float) -> None:
    with pytest.raises(ContractViolation, match="ratio"):
        require_unit_interval(value, "ratio")
