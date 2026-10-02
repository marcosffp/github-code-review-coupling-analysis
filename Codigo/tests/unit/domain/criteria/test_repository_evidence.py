from datetime import UTC, datetime

import pytest

from revarq.domain.criteria.criterion import CriterionResult, RepositoryCriterion
from revarq.domain.criteria.repository_evidence import RepositoryEvidence
from revarq.domain.errors import ContractViolation
from revarq.domain.models.window_index import WindowIndex
from tests.fakes.fake_evidence import FakeEvidence


def test_fake_evidence_conforms_to_the_protocol() -> None:
    evidence: RepositoryEvidence = FakeEvidence()

    assert evidence.metadata().primary_language == "Python"
    assert evidence.now() == datetime(2026, 1, 1, tzinfo=UTC)
    assert evidence.stable_release_count() == 10
    assert evidence.merged_prs_last_24_months() == 200
    assert evidence.distinct_human_reviewers() == 10
    assert evidence.reviewed_ratio() == 0.9
    assert evidence.bot_ratio() == 0.1
    assert evidence.eligible_prs_per_window() == {WindowIndex(n): 4 for n in range(1, 6)}
    assert evidence.merged_at_ratio() == 1.0
    assert evidence.module_count() == 10
    assert evidence.extractor_succeeds() is True


class _AlwaysPasses:
    code = "CX"

    def evaluate(self, evidence: RepositoryEvidence) -> CriterionResult:
        return CriterionResult(self.code, True, "ok")


def test_criterion_protocol_is_satisfiable() -> None:
    criterion: RepositoryCriterion = _AlwaysPasses()

    assert criterion.evaluate(FakeEvidence()) == CriterionResult("CX", True, "ok")


@pytest.mark.parametrize(("code", "detail"), [("", "ok"), ("  ", "ok"), ("C1", ""), ("C1", " ")])
def test_criterion_result_rejects_blank_fields(code: str, detail: str) -> None:
    with pytest.raises(ContractViolation):
        CriterionResult(code, True, detail)
