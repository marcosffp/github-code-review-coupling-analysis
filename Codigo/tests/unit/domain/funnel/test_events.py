from datetime import UTC, datetime, timedelta

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.funnel.events import (
    FunnelEventRecord,
    StageCost,
    event_result,
    stage_outcomes,
)
from revarq.domain.funnel.states import CriterionOutcome, CriterionState, Rq
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId

_T0 = datetime(2026, 10, 24, tzinfo=UTC)


def _outcome(code: str, state: CriterionState) -> CriterionOutcome:
    return CriterionOutcome(code, state, f"{code} {state.value}", "1", ">= 2")


def test_the_worst_criterion_decides_the_stage_result() -> None:
    passing = _outcome("A1", CriterionState.PASSA)
    rejecting = _outcome("A3", CriterionState.REPROVA)

    assert event_result([passing, rejecting], persistent=False) == ("REPROVA", rejecting)
    assert event_result([passing], persistent=False)[0] == "PASSA"
    assert event_result([_outcome("A1", CriterionState.INDETERMINADO)], persistent=False)[0] == (
        "INDET"
    )


def test_a_failure_on_the_last_attempt_is_persistent() -> None:
    failed = _outcome("T6", CriterionState.FALHA)

    assert event_result([failed], persistent=False)[0] == "FALHA"
    assert event_result([failed], persistent=True)[0] == "FP"
    assert event_result([], persistent=False) == ("PASSA", None)


def test_the_general_stages_follow_rq1_and_the_structure_follows_the_structural_rqs() -> None:
    outcomes = {
        Rq.RQ1: {"A1": _outcome("A1", CriterionState.PASSA)},
        Rq.RQ3: {
            "A1": _outcome("A1", CriterionState.REPROVA),  # 30 humanos: exigência estrutural
            "S1": _outcome("S1", CriterionState.PASSA),
        },
        Rq.RQ4: {"S1": _outcome("S1", CriterionState.REPROVA)},
    }

    harvest = stage_outcomes("harvest", outcomes)
    structure = stage_outcomes("structure", outcomes)

    assert [(o.code, o.state) for o in harvest] == [("A1", CriterionState.PASSA)]
    assert [(o.code, o.state) for o in structure] == [("S1", CriterionState.REPROVA)]


def test_stage_cost_rejects_negative_and_backwards_values() -> None:
    assert StageCost(_T0, _T0 + timedelta(seconds=3)).seconds == 3
    with pytest.raises(ContractViolation):
        StageCost(_T0, _T0 - timedelta(seconds=1))
    with pytest.raises(ContractViolation):
        StageCost(_T0, _T0, graphql_requests=-1)


def test_an_event_validates_stage_result_and_counters() -> None:
    def build(**changes: object) -> FunnelEventRecord:
        values: dict[str, object] = {
            "repo_id": RepoId("a", "b"), "language": Language.PYTHON, "stage": "t6",
            "round": 1, "attempt": 1, "result": "PASSA", "reason": "ok", "value": "30",
            "threshold": ">= 20", "criterion_version": "v1.3.0", "started_at": _T0,
            "finished_at": _T0 + timedelta(seconds=2), "rate_limit_wait_seconds": 0.0,
            "graphql_requests": 1, "rest_requests": 2, "search_requests": 3,
            "cpu_seconds": 0.1, "run_id": "r1",
        }  # fmt: skip
        return FunnelEventRecord(**{**values, **changes})  # type: ignore[arg-type]

    event = build()
    assert (event.seconds, event.requests) == (2.0, 6)
    with pytest.raises(ContractViolation):
        build(stage="clone")
    with pytest.raises(ContractViolation):
        build(result="MAYBE")
    with pytest.raises(ContractViolation):
        build(attempt=0)
