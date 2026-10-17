"""Matriz critério por RQ e precedência da decisão (seção 3.5)."""

from collections.abc import Mapping

from revarq.domain.errors import ContractViolation
from revarq.domain.funnel.states import CriterionOutcome, CriterionState, Decision, Rq

__all__ = ["APPROVAL_RQ", "FUNNEL_ORDER", "REQUIRED_CRITERIA", "decide", "is_approved"]

FUNNEL_ORDER: tuple[str, ...] = ("T1", "T2", "T5", "T7", "T6", "A1", "A3", "S2", "S1", "A2")

_GENERAL = ("T1", "T2", "T5", "T7", "T6", "A1", "A3")
_STRUCTURAL = (*_GENERAL, "S2")

REQUIRED_CRITERIA: Mapping[Rq, tuple[str, ...]] = {
    Rq.RQ1: _GENERAL,
    Rq.RQ2: (*_STRUCTURAL, "S1"),
    Rq.RQ3: (*_STRUCTURAL, "S1"),
    Rq.RQ4: (*_STRUCTURAL, "S1", "A2"),
}

APPROVAL_RQ = Rq.RQ1
"""Aprovado = elegível a ao menos uma RQ, o que equivale a elegível à RQ1."""

_UNRESOLVED = (CriterionState.FALHA, CriterionState.FALHA_PERSISTENTE)


def decide(rq: Rq, outcomes: Mapping[str, CriterionOutcome]) -> tuple[Decision, str | None]:
    """Decisão da RQ e, se reprovada, o primeiro critério reprovado na ordem do funil.

    Precedência: ``REPROVA`` > ``INDETERMINADO`` > ``FALHA`` > todos ``PASSA``. Um critério
    ainda não avaliado conta como ``INDETERMINADO``, mas só depois de uma ``FALHA`` já registrada
    (a avaliação parou nela: o repositório fica ``NAO_DETERMINADO``).
    """
    unknown = set(outcomes) - set(FUNNEL_ORDER)
    if unknown:
        raise ContractViolation(f"unknown criteria: {sorted(unknown)}")
    required = sorted(REQUIRED_CRITERIA[rq], key=FUNNEL_ORDER.index)
    present = {code: outcomes[code].state for code in required if code in outcomes}
    for code in required:
        if present.get(code) is CriterionState.REPROVA:
            return Decision.NAO_ELEGIVEL, code
    explicit = set(present.values())
    if CriterionState.INDETERMINADO in explicit:
        return Decision.INDETERMINADO, None
    if explicit & set(_UNRESOLVED):
        return Decision.NAO_DETERMINADO, None
    if len(present) < len(required):
        return Decision.INDETERMINADO, None
    return Decision.ELEGIVEL, None


def is_approved(outcomes: Mapping[str, CriterionOutcome]) -> bool:
    return decide(APPROVAL_RQ, outcomes)[0] is Decision.ELEGIVEL
