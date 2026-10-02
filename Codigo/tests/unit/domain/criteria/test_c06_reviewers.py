import pytest

from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.c06_reviewers import DistinctReviewersCriterion
from revarq.domain.errors import ContractViolation
from tests.fakes.fake_evidence import FakeEvidence


def _criterion(thresholds: AcceptanceThresholds | None = None) -> DistinctReviewersCriterion:
    return DistinctReviewersCriterion(thresholds or AcceptanceThresholds())


def test_code() -> None:
    assert _criterion().code == "C6"


def test_passes_above_the_threshold() -> None:
    result = _criterion().evaluate(FakeEvidence(human_reviewers=12))

    assert result.passed is True
    assert result.code == "C6"


def test_passes_exactly_at_the_threshold() -> None:
    result = _criterion().evaluate(FakeEvidence(human_reviewers=5))

    assert result.passed is True
    assert result.detail == "distinct_human_reviewers=5 >= 5"


def test_fails_below_the_threshold() -> None:
    result = _criterion().evaluate(FakeEvidence(human_reviewers=4))

    assert result.passed is False
    assert result.detail == "distinct_human_reviewers=4 < 5"


def test_uses_the_configured_threshold() -> None:
    criterion = _criterion(AcceptanceThresholds(min_distinct_reviewers=1))

    assert criterion.evaluate(FakeEvidence(human_reviewers=1)).passed is True
    assert criterion.evaluate(FakeEvidence(human_reviewers=0)).passed is False


def test_rejects_negative_reviewer_count() -> None:
    with pytest.raises(ContractViolation):
        _criterion().evaluate(FakeEvidence(human_reviewers=-1))
