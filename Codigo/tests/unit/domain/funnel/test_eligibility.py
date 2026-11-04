from collections.abc import Mapping

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.funnel.eligibility import FUNNEL_ORDER, REQUIRED_CRITERIA, decide, is_approved
from revarq.domain.funnel.states import CriterionOutcome, CriterionState, Decision, Rq


def _outcomes(**states: CriterionState) -> Mapping[str, CriterionOutcome]:
    return {code: CriterionOutcome(code, state, "x") for code, state in states.items()}


_ALL = dict.fromkeys(FUNNEL_ORDER, CriterionState.PASSA)


def _with(**changes: CriterionState) -> Mapping[str, CriterionOutcome]:
    return _outcomes(**{**_ALL, **changes})


def test_all_pass_is_eligible_for_every_rq() -> None:
    for rq in Rq:
        assert decide(rq, _with()) == (Decision.ELEGIVEL, None)


def test_failing_a_structural_criterion_keeps_rq1_eligible() -> None:
    outcomes = _with(S1=CriterionState.REPROVA)
    assert decide(Rq.RQ1, outcomes)[0] is Decision.ELEGIVEL
    assert decide(Rq.RQ3, outcomes) == (Decision.NAO_ELEGIVEL, "S1")
    assert not is_approved(outcomes)  # a meta é a RQ4: a estrutura reprovada deixa de aprovar


def test_rq2_and_rq3_use_different_s1_but_same_slot() -> None:
    assert "A2" in REQUIRED_CRITERIA[Rq.RQ4]
    assert "A2" not in REQUIRED_CRITERIA[Rq.RQ3]
    assert "A1" in REQUIRED_CRITERIA[Rq.RQ2]


def test_reproves_report_first_failed_criterion_in_funnel_order() -> None:
    outcomes = _with(A3=CriterionState.REPROVA, T6=CriterionState.REPROVA)
    assert decide(Rq.RQ1, outcomes) == (Decision.NAO_ELEGIVEL, "T6")


def test_precedence_reprova_over_indeterminado_over_falha() -> None:
    mixed = _with(A3=CriterionState.INDETERMINADO, S2=CriterionState.FALHA)
    assert decide(Rq.RQ3, mixed) == (Decision.INDETERMINADO, None)
    assert decide(Rq.RQ3, _with(S2=CriterionState.FALHA_PERSISTENTE)) == (
        Decision.NAO_DETERMINADO,
        None,
    )
    both = _with(S2=CriterionState.INDETERMINADO, A1=CriterionState.REPROVA)
    assert decide(Rq.RQ3, both) == (Decision.NAO_ELEGIVEL, "A1")


def test_missing_criterion_is_indeterminate_and_not_approved() -> None:
    partial = _outcomes(T1=CriterionState.PASSA)
    assert decide(Rq.RQ1, partial) == (Decision.INDETERMINADO, None)
    assert not is_approved(partial)


def test_unknown_criterion_code_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation):
        decide(Rq.RQ1, _outcomes(**{"U3": CriterionState.PASSA}))


def test_t7_is_required_by_every_rq_and_runs_after_t5_and_before_t6() -> None:
    assert all("T7" in REQUIRED_CRITERIA[rq] for rq in Rq)
    assert FUNNEL_ORDER.index("T5") < FUNNEL_ORDER.index("T7") < FUNNEL_ORDER.index("T6")
    for rq in Rq:
        assert decide(rq, _with(T7=CriterionState.REPROVA)) == (Decision.NAO_ELEGIVEL, "T7")
