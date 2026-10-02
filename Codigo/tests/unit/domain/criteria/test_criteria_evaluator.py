import pytest

from revarq.domain.criteria.criteria_evaluator import CriteriaEvaluator, CriteriaOutcome
from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.criteria.repository_evidence import RepositoryEvidence
from revarq.domain.errors import ContractViolation
from tests.fakes.fake_evidence import FakeEvidence


class _Stub:
    def __init__(self, code: str, passed: bool) -> None:
        self.code = code
        self._passed = passed
        self.calls = 0

    def evaluate(self, evidence: RepositoryEvidence) -> CriterionResult:
        self.calls += 1
        return CriterionResult(self.code, self._passed, "stub")


def test_all_criteria_pass() -> None:
    criteria = [_Stub("C1", True), _Stub("C2", True)]

    outcome = CriteriaEvaluator(criteria).evaluate(FakeEvidence())

    assert outcome.passed is True
    assert outcome.failed_codes == ()
    assert [result.code for result in outcome.results] == ["C1", "C2"]


def test_stops_at_first_failure_and_skips_the_rest() -> None:
    first, failing, last = _Stub("C1", True), _Stub("C3", False), _Stub("C4", True)

    outcome = CriteriaEvaluator([first, failing, last]).evaluate(FakeEvidence())

    assert outcome.passed is False
    assert outcome.failed_codes == ("C3",)
    assert [result.code for result in outcome.results] == ["C1", "C3"]
    assert (first.calls, failing.calls, last.calls) == (1, 1, 0)


def test_first_criterion_failing_evaluates_only_it() -> None:
    first, second = _Stub("C1", False), _Stub("C2", True)

    outcome = CriteriaEvaluator([first, second]).evaluate(FakeEvidence())

    assert outcome.failed_codes == ("C1",)
    assert second.calls == 0


def test_evaluator_is_reusable_and_not_affected_by_later_list_mutation() -> None:
    criteria = [_Stub("C1", True)]
    evaluator = CriteriaEvaluator(criteria)
    criteria.append(_Stub("C2", False))

    assert evaluator.evaluate(FakeEvidence()).passed is True
    assert evaluator.evaluate(FakeEvidence()).passed is True


def test_rejects_empty_criteria() -> None:
    with pytest.raises(ContractViolation):
        CriteriaEvaluator([])


def test_outcome_rejects_empty_results() -> None:
    with pytest.raises(ContractViolation):
        CriteriaOutcome(())


def test_outcome_freezes_results_to_tuple() -> None:
    results = [CriterionResult("C1", True, "ok")]

    outcome = CriteriaOutcome(results)  # type: ignore[arg-type]

    assert outcome.results == (CriterionResult("C1", True, "ok"),)
