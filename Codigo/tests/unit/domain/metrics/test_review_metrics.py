import math

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.metrics.review_metrics import iteration_rate, relative_coverage, review_density


@pytest.mark.parametrize(
    ("comments", "files", "expected"),
    [(5, 4, 1.25), (0, 3, 0.0)],
)
def test_review_density(comments: int, files: int, expected: float) -> None:
    assert review_density(comments, files) == pytest.approx(expected)


def test_review_density_rejects_zero_production_files() -> None:
    with pytest.raises(ContractViolation):
        review_density(1, 0)


@pytest.mark.parametrize(
    ("iterations", "hours", "expected"),
    [(2, 96, 0.5), (3, 5, 3.0), (0, 48, 0.0)],
)
def test_iteration_rate(iterations: int, hours: float, expected: float) -> None:
    assert iteration_rate(iterations, hours) == pytest.approx(expected)


@pytest.mark.parametrize(("discussed", "expected"), [(2, 0.5), (0, 0.0)])
def test_relative_coverage(discussed: int, expected: float) -> None:
    assert relative_coverage(discussed, 4) == pytest.approx(expected)


def test_relative_coverage_rejects_discussed_above_production() -> None:
    with pytest.raises(ContractViolation):
        relative_coverage(5, 4)


def test_relative_coverage_rejects_zero_production_files() -> None:
    with pytest.raises(ContractViolation):
        relative_coverage(0, 0)


def test_review_density_rejects_negative_comment_count() -> None:
    with pytest.raises(ContractViolation):
        review_density(-1, 3)


def test_iteration_rate_rejects_negative_iteration_count() -> None:
    with pytest.raises(ContractViolation):
        iteration_rate(-1, 48)


@pytest.mark.parametrize("hours", [-1.0, math.nan, math.inf])
def test_iteration_rate_rejects_invalid_merge_time(hours: float) -> None:
    with pytest.raises(ContractViolation):
        iteration_rate(1, hours)


def test_relative_coverage_rejects_negative_discussed_files() -> None:
    with pytest.raises(ContractViolation):
        relative_coverage(-1, 4)
