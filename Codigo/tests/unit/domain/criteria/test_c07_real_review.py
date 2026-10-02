import math

import pytest

from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.c07_real_review import RealReviewCriterion
from revarq.domain.errors import ContractViolation
from tests.fakes.fake_evidence import FakeEvidence


def _criterion(thresholds: AcceptanceThresholds | None = None) -> RealReviewCriterion:
    return RealReviewCriterion(thresholds or AcceptanceThresholds())


def test_code() -> None:
    assert _criterion().code == "C7"


def test_passes_above_the_threshold() -> None:
    result = _criterion().evaluate(FakeEvidence(reviewed=0.9))

    assert result.passed is True
    assert result.code == "C7"


def test_passes_exactly_at_the_threshold() -> None:
    result = _criterion().evaluate(FakeEvidence(reviewed=0.5))

    assert result.passed is True
    assert result.detail == "reviewed_ratio=0.5 >= 0.5"


def test_fails_below_the_threshold() -> None:
    result = _criterion().evaluate(FakeEvidence(reviewed=0.49))

    assert result.passed is False
    assert result.detail == "reviewed_ratio=0.49 < 0.5"


def test_passes_with_full_coverage_and_fails_with_none() -> None:
    assert _criterion().evaluate(FakeEvidence(reviewed=1.0)).passed is True
    assert _criterion().evaluate(FakeEvidence(reviewed=0.0)).passed is False


def test_uses_the_configured_threshold() -> None:
    criterion = _criterion(AcceptanceThresholds(min_reviewed_ratio=0.0))

    assert criterion.evaluate(FakeEvidence(reviewed=0.0)).passed is True


@pytest.mark.parametrize("ratio", [-0.1, 1.1, math.nan, math.inf])
def test_rejects_ratio_outside_unit_interval(ratio: float) -> None:
    with pytest.raises(ContractViolation):
        _criterion().evaluate(FakeEvidence(reviewed=ratio))
