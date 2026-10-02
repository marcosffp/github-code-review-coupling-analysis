import pytest

from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.c11_modules import ModulesCriterion
from revarq.domain.errors import ContractViolation
from tests.fakes.fake_evidence import FakeEvidence


def _criterion(thresholds: AcceptanceThresholds | None = None) -> ModulesCriterion:
    return ModulesCriterion(thresholds or AcceptanceThresholds())


def test_code() -> None:
    assert _criterion().code == "C11"


def test_passes_above_the_threshold() -> None:
    result = _criterion().evaluate(FakeEvidence(modules=30))

    assert result.passed is True
    assert result.code == "C11"


def test_passes_exactly_at_the_threshold() -> None:
    result = _criterion().evaluate(FakeEvidence(modules=5))

    assert result.passed is True
    assert result.detail == "module_count=5 >= 5"


def test_fails_below_the_threshold() -> None:
    result = _criterion().evaluate(FakeEvidence(modules=4))

    assert result.passed is False
    assert result.detail == "module_count=4 < 5"


def test_fails_with_no_modules() -> None:
    assert _criterion().evaluate(FakeEvidence(modules=0)).passed is False


def test_uses_the_configured_threshold() -> None:
    criterion = _criterion(AcceptanceThresholds(min_modules=2))

    assert criterion.evaluate(FakeEvidence(modules=2)).passed is True
    assert criterion.evaluate(FakeEvidence(modules=1)).passed is False


def test_rejects_negative_module_count() -> None:
    with pytest.raises(ContractViolation):
        _criterion().evaluate(FakeEvidence(modules=-1))
