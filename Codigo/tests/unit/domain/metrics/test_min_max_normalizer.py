import math

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.metrics.min_max_normalizer import MinMaxNormalizer


def test_normalizes_within_range() -> None:
    normalizer = MinMaxNormalizer.fit([0, 10])

    assert normalizer.normalize(5) == pytest.approx(0.5)
    assert normalizer.normalize(0) == pytest.approx(0.0)
    assert normalizer.normalize(10) == pytest.approx(1.0)


def test_fit_exposes_bounds() -> None:
    normalizer = MinMaxNormalizer.fit([4, 2, 8])

    assert (normalizer.minimum, normalizer.maximum) == (2, 8)


def test_constant_values_normalize_to_zero() -> None:
    assert MinMaxNormalizer.fit([3, 3, 3]).normalize(3) == 0.0


def test_near_equal_bounds_are_treated_as_constant() -> None:
    normalizer = MinMaxNormalizer.fit([0.3, 0.1 + 0.2])

    assert normalizer.normalize(0.3) == 0.0


@pytest.mark.parametrize(("value", "expected"), [(-1e-13, 0.0), (10 + 1e-12, 1.0)])
def test_values_within_tolerance_of_a_bound_are_clamped(value: float, expected: float) -> None:
    assert MinMaxNormalizer.fit([0, 10]).normalize(value) == expected


@pytest.mark.parametrize("value", [-5, 50])
def test_out_of_range_values_are_rejected(value: float) -> None:
    with pytest.raises(ContractViolation):
        MinMaxNormalizer.fit([0, 10]).normalize(value)


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_non_finite_value_is_rejected(value: float) -> None:
    with pytest.raises(ContractViolation):
        MinMaxNormalizer.fit([0, 10]).normalize(value)


def test_empty_fit_is_rejected() -> None:
    with pytest.raises(ContractViolation):
        MinMaxNormalizer.fit([])


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_fit_rejects_non_finite_values(bad: float) -> None:
    with pytest.raises(ContractViolation):
        MinMaxNormalizer.fit([0, bad])


@pytest.mark.parametrize(
    ("minimum", "maximum"),
    [(2.0, 1.0), (math.nan, 1.0), (0.0, math.inf), (-math.inf, 0.0)],
)
def test_invalid_construction_is_rejected(minimum: float, maximum: float) -> None:
    with pytest.raises(ContractViolation):
        MinMaxNormalizer(minimum, maximum)
