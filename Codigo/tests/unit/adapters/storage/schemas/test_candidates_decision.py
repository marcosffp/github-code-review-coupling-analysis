from revarq.adapters.storage.schemas.candidates_decision import (
    CANDIDATE_DECISION_SCHEMA,
    CANDIDATE_EVALUATION_SCHEMA,
)
from revarq.domain.funnel.records import CriterionEvaluationRecord, FunnelDecisionRecord
from revarq.domain.funnel.states import CriterionState, Decision, Rq
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId

_REPO = RepoId("psf", "requests")


def test_decision_round_trip_with_and_without_a_failed_criterion() -> None:
    approved = FunnelDecisionRecord(
        _REPO, Language.PYTHON, 3, Decision.ELEGIVEL, Decision.ELEGIVEL,
        Decision.NAO_ELEGIVEL, Decision.INDETERMINADO, None,
    )  # fmt: skip
    rejected = FunnelDecisionRecord(
        _REPO, Language.PYTHON, 4, Decision.NAO_ELEGIVEL, Decision.NAO_ELEGIVEL,
        Decision.NAO_ELEGIVEL, Decision.NAO_ELEGIVEL, "T6", 2,
    )  # fmt: skip
    for record in (approved, rejected):
        assert CANDIDATE_DECISION_SCHEMA.decode(CANDIDATE_DECISION_SCHEMA.encode(record)) == record
    assert CANDIDATE_DECISION_SCHEMA.key == ("repo_id",)


def test_evaluation_round_trip_and_composite_key() -> None:
    record = CriterionEvaluationRecord(
        _REPO, Rq.RQ3, "S1", CriterionState.REPROVA, "modules=2 < 3", "2", ">= 3"
    )
    row = CANDIDATE_EVALUATION_SCHEMA.encode(record)

    assert CANDIDATE_EVALUATION_SCHEMA.decode(row) == record
    assert CANDIDATE_EVALUATION_SCHEMA.key == ("repo_id", "rq", "criterio")


def test_persistent_failure_needs_two_attempts() -> None:
    once = FunnelDecisionRecord(
        _REPO, Language.PYTHON, 1, Decision.NAO_DETERMINADO, Decision.NAO_DETERMINADO,
        Decision.NAO_DETERMINADO, Decision.NAO_DETERMINADO, None,
    )  # fmt: skip
    assert once.retryable
    assert not once.resolved
    twice = FunnelDecisionRecord(
        _REPO, Language.PYTHON, 1, Decision.NAO_DETERMINADO, Decision.NAO_DETERMINADO,
        Decision.NAO_DETERMINADO, Decision.NAO_DETERMINADO, None, 2,
    )  # fmt: skip
    assert twice.persistent_failure
    assert twice.resolved
    assert not twice.retryable
