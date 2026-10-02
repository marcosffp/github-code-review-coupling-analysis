import math

import pytest

from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.c10_merged_at import MergedAtCoverageCriterion
from revarq.domain.errors import ContractViolation
from tests.fakes.fake_evidence import FakeEvidence


def _criterion(thresholds: AcceptanceThresholds | None = None) -> MergedAtCoverageCriterion:
    return MergedAtCoverageCriterion(thresholds or AcceptanceThresholds())


def test_code() -> None:
    assert _criterion().code == "C10"


def test_passes_above_the_threshold() -> None:
    result = _criterion().evaluate(FakeEvidence(merged_at=0.95))

    assert result.passed is True
    assert result.code == "C10"


def test_passes_exactly_at_the_threshold() -> None:
    result = _criterion().evaluate(FakeEvidence(merged_at=0.8))

    assert result.passed is True
    assert result.detail == "merged_at_ratio=0.8 >= 0.8"


def test_fails_below_the_threshold() -> None:
    result = _criterion().evaluate(FakeEvidence(merged_at=0.79))

    assert result.passed is False
    assert result.detail == "merged_at_ratio=0.79 < 0.8"


def test_fails_with_no_coverage() -> None:
    assert _criterion().evaluate(FakeEvidence(merged_at=0.0)).passed is False


def test_uses_the_configured_threshold() -> None:
    criterion = _criterion(AcceptanceThresholds(min_merged_at_ratio=1.0))

    assert criterion.evaluate(FakeEvidence(merged_at=1.0)).passed is True
    assert criterion.evaluate(FakeEvidence(merged_at=0.99)).passed is False


@pytest.mark.parametrize("ratio", [-0.1, 1.1, math.nan, math.inf])
def test_rejects_ratio_outside_unit_interval(ratio: float) -> None:
    with pytest.raises(ContractViolation):
        _criterion().evaluate(FakeEvidence(merged_at=ratio))
