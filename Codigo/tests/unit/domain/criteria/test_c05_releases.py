from dataclasses import replace

import pytest

from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.c05_releases import StableReleasesCriterion
from revarq.domain.errors import ContractViolation
from tests.fakes.fake_evidence import FakeEvidence


def _criterion(thresholds: AcceptanceThresholds | None = None) -> StableReleasesCriterion:
    return StableReleasesCriterion(thresholds or AcceptanceThresholds())


def test_code() -> None:
    assert _criterion().code == "C5"


def test_passes_above_the_threshold() -> None:
    result = _criterion().evaluate(FakeEvidence(stable_releases=20))

    assert result.passed is True
    assert result.code == "C5"


def test_passes_exactly_at_the_threshold() -> None:
    result = _criterion().evaluate(FakeEvidence(stable_releases=6))

    assert result.passed is True
    assert result.detail == "stable_release_count=6 >= 6"


def test_fails_below_the_threshold() -> None:
    result = _criterion().evaluate(FakeEvidence(stable_releases=5))

    assert result.passed is False
    assert result.detail == "stable_release_count=5 < 6"


def test_fails_with_no_releases() -> None:
    assert _criterion().evaluate(FakeEvidence(stable_releases=0)).passed is False


def test_uses_the_configured_threshold() -> None:
    criterion = _criterion(replace(AcceptanceThresholds(), min_stable_releases=2))

    assert criterion.evaluate(FakeEvidence(stable_releases=2)).passed is True
    assert criterion.evaluate(FakeEvidence(stable_releases=1)).passed is False


def test_rejects_negative_release_count() -> None:
    with pytest.raises(ContractViolation):
        _criterion().evaluate(FakeEvidence(stable_releases=-1))
