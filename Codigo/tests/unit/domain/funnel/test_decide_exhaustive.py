"""Confere ``decide`` contra uma implementação de referência em todas as combinações de estados."""

from itertools import product

import pytest

from revarq.domain.funnel.eligibility import FUNNEL_ORDER, REQUIRED_CRITERIA, decide
from revarq.domain.funnel.states import CriterionOutcome, CriterionState, Decision, Rq

_STATES = (
    CriterionState.PASSA,
    CriterionState.REPROVA,
    CriterionState.INDETERMINADO,
    CriterionState.FALHA,
)


def _reference(rq: Rq, states: dict[str, CriterionState]) -> tuple[Decision, str | None]:
    """Seção 3.5: qualquer REPROVA > qualquer INDETERMINADO > qualquer FALHA > todos PASSA."""
    ordered = sorted(REQUIRED_CRITERIA[rq], key=FUNNEL_ORDER.index)
    for code in ordered:
        if states[code] is CriterionState.REPROVA:
            return Decision.NAO_ELEGIVEL, code
    values = set(states.values())
    if CriterionState.INDETERMINADO in values:
        return Decision.INDETERMINADO, None
    if CriterionState.FALHA in values:
        return Decision.NAO_DETERMINADO, None
    return Decision.ELEGIVEL, None


def _outcomes(states: dict[str, CriterionState]) -> dict[str, CriterionOutcome]:
    return {code: CriterionOutcome(code, state, "x") for code, state in states.items()}


@pytest.mark.parametrize("rq", list(Rq))
def test_every_combination_of_states_matches_the_reference(rq: Rq) -> None:
    codes = sorted(REQUIRED_CRITERIA[rq], key=FUNNEL_ORDER.index)
    checked = 0
    for combination in product(_STATES, repeat=len(codes)):
        states = dict(zip(codes, combination, strict=True))
        assert decide(rq, _outcomes(states)) == _reference(rq, states), states
        checked += 1
    assert checked == len(_STATES) ** len(codes)


def test_a_persistent_failure_decides_like_a_failure() -> None:
    codes = sorted(REQUIRED_CRITERIA[Rq.RQ3], key=FUNNEL_ORDER.index)
    for position in range(len(codes)):
        plain = dict.fromkeys(codes, CriterionState.PASSA)
        plain[codes[position]] = CriterionState.FALHA
        persistent = {**plain, codes[position]: CriterionState.FALHA_PERSISTENTE}
        assert decide(Rq.RQ3, _outcomes(plain)) == decide(Rq.RQ3, _outcomes(persistent))


def test_the_structural_rqs_require_everything_rq1_requires() -> None:
    for rq in (Rq.RQ2, Rq.RQ3, Rq.RQ4):
        assert set(REQUIRED_CRITERIA[Rq.RQ1]) <= set(REQUIRED_CRITERIA[rq])
    assert "A2" in REQUIRED_CRITERIA[Rq.RQ4]
    assert "A2" not in REQUIRED_CRITERIA[Rq.RQ3]


def test_a_failure_on_a_criterion_outside_the_rq_does_not_change_that_rq() -> None:
    states = dict.fromkeys(REQUIRED_CRITERIA[Rq.RQ1], CriterionState.PASSA)
    outcomes = _outcomes(states)
    outcomes["S2"] = CriterionOutcome("S2", CriterionState.REPROVA, "x")
    outcomes["A2"] = CriterionOutcome("A2", CriterionState.FALHA, "x")

    assert decide(Rq.RQ1, outcomes) == (Decision.ELEGIVEL, None)


def test_funnel_order_lists_exactly_the_criteria_the_rqs_use() -> None:
    used = {code for codes in REQUIRED_CRITERIA.values() for code in codes}

    assert used == set(FUNNEL_ORDER)
    assert len(FUNNEL_ORDER) == len(set(FUNNEL_ORDER))
