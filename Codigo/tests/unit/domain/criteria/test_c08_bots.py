import math

import pytest

from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.c08_bots import BotShareCriterion
from revarq.domain.errors import ContractViolation
from tests.fakes.fake_evidence import FakeEvidence


def _criterion(thresholds: AcceptanceThresholds | None = None) -> BotShareCriterion:
    return BotShareCriterion(thresholds or AcceptanceThresholds())


def test_code() -> None:
    assert _criterion().code == "C8"


def test_passes_below_the_threshold() -> None:
    result = _criterion().evaluate(FakeEvidence(bots=0.1))

    assert result.passed is True
    assert result.code == "C8"


def test_fails_exactly_at_the_threshold() -> None:
    result = _criterion().evaluate(FakeEvidence(bots=0.5))

    assert result.passed is False
    assert result.detail == "bot_ratio=0.5 >= 0.5"


def test_passes_just_below_the_threshold() -> None:
    result = _criterion().evaluate(FakeEvidence(bots=0.49))

    assert result.passed is True
    assert result.detail == "bot_ratio=0.49 < 0.5"


def test_fails_above_the_threshold() -> None:
    assert _criterion().evaluate(FakeEvidence(bots=0.9)).passed is False


def test_passes_with_no_bots() -> None:
    assert _criterion().evaluate(FakeEvidence(bots=0.0)).passed is True


def test_uses_the_configured_threshold() -> None:
    criterion = _criterion(AcceptanceThresholds(max_bot_ratio=0.1))

    assert criterion.evaluate(FakeEvidence(bots=0.09)).passed is True
    assert criterion.evaluate(FakeEvidence(bots=0.1)).passed is False


@pytest.mark.parametrize("ratio", [-0.1, 1.1, math.nan, math.inf])
def test_rejects_ratio_outside_unit_interval(ratio: float) -> None:
    with pytest.raises(ContractViolation):
        _criterion().evaluate(FakeEvidence(bots=ratio))
