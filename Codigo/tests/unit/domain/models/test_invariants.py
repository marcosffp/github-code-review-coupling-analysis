import math

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import (
    require_finite,
    require_jobs,
    require_non_blank,
    require_non_negative,
    require_relative_path,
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


@pytest.mark.parametrize("value", ["a", " a ", "main"])
def test_require_non_blank_accepts_text(value: str) -> None:
    require_non_blank(value, "name")


@pytest.mark.parametrize("value", ["", " ", "\t\n"])
def test_require_non_blank_rejects_blank(value: str) -> None:
    with pytest.raises(ContractViolation, match="name"):
        require_non_blank(value, "name")


@pytest.mark.parametrize(
    "value", ["a", "a/b.py", "src/pkg/__init__.py", "a b/c", " a", "a ", "a/b\n"]
)
def test_require_relative_path_accepts_canonical_paths(value: str) -> None:
    require_relative_path(value, "path")


@pytest.mark.parametrize(
    "value",
    ["", "/a", "a/", "a//b", "./a", "a/./b", "../a", "a/..", "a\\b", " ", "\t"],
)
def test_require_relative_path_rejects_non_canonical_paths(value: str) -> None:
    with pytest.raises(ContractViolation, match="path"):
        require_relative_path(value, "path")


@pytest.mark.parametrize("value", [1, 8, 32])
def test_require_jobs_accepts_the_range(value: int) -> None:
    require_jobs(value, "jobs")


@pytest.mark.parametrize("value", [0, -3, 33, True])
def test_require_jobs_rejects_outside_the_range_and_bool(value: int) -> None:
    with pytest.raises(ContractViolation, match=r"jobs must be an integer from 1 to 32"):
        require_jobs(value, "jobs")
