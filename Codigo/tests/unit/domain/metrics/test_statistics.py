import math

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.metrics.statistics import mean_or_none


def test_ignores_missing_values() -> None:
    assert mean_or_none([0.5, None, 1.0]) == pytest.approx(0.75)


def test_empty_is_none() -> None:
    assert mean_or_none([]) is None


def test_only_missing_is_none() -> None:
    assert mean_or_none([None]) is None


def test_uses_exact_summation() -> None:
    assert mean_or_none([0.1] * 10) == 0.1


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_rejects_non_finite_values(bad: float) -> None:
    with pytest.raises(ContractViolation):
        mean_or_none([1.0, bad])


def test_accepts_generators() -> None:
    assert mean_or_none(v for v in (1.0, 3.0)) == pytest.approx(2.0)
