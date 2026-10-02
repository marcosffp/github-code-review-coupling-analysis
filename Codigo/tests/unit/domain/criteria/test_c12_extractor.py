from revarq.domain.criteria.c12_extractor import ExtractorCriterion
from tests.fakes.fake_evidence import FakeEvidence


def test_code() -> None:
    assert ExtractorCriterion().code == "C12"


def test_passes_when_the_extractor_succeeds() -> None:
    result = ExtractorCriterion().evaluate(FakeEvidence(extractor_ok=True))

    assert result.passed is True
    assert result.code == "C12"
    assert result.detail == "extractor_succeeds=True"


def test_fails_when_the_extractor_fails() -> None:
    result = ExtractorCriterion().evaluate(FakeEvidence(extractor_ok=False))

    assert result.passed is False
    assert result.detail == "extractor_succeeds=False"
