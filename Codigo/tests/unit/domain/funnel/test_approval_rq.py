"""A meta e a parada olham a RQ4 (``APPROVAL_RQ``): quem só é elegível à RQ1 não é aprovado."""

from revarq.domain.funnel.eligibility import APPROVAL_RQ
from revarq.domain.funnel.records import FunnelDecisionRecord
from revarq.domain.funnel.states import Decision, Rq
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId

_E, _N, _U = Decision.ELEGIVEL, Decision.NAO_ELEGIVEL, Decision.NAO_DETERMINADO


def _record(
    rq1: Decision = _E,
    rq2: Decision = _E,
    rq3: Decision = _E,
    rq4: Decision = _E,
    attempts: int = 1,
) -> FunnelDecisionRecord:
    return FunnelDecisionRecord(
        RepoId("acme", "r"), Language.PYTHON, 1, rq1, rq2, rq3, rq4, None, attempts
    )


def test_the_goal_rq_is_rq4() -> None:
    assert APPROVAL_RQ is Rq.RQ4


def test_only_a_repository_eligible_for_rq4_is_approved() -> None:
    assert _record().approved
    assert not _record(rq4=_N).approved
    assert not _record(rq2=_N, rq3=_N, rq4=_N).approved


def test_a_repository_eligible_only_for_rq1_is_not_approved() -> None:
    only_rq1 = _record(rq2=_N, rq3=_N, rq4=_N)

    assert only_rq1.rq1 is _E
    assert not only_rq1.approved
    assert only_rq1.resolved  # decidido (não aprovado), não pendente


def test_rq2_does_not_decide_the_approval() -> None:
    assert _record(rq2=_N).approved  # a RQ2 não está contida na RQ4: só vale dentro dela
    assert not _record(rq1=_E, rq2=_E, rq3=_E, rq4=_N).approved


def test_an_undetermined_goal_rq_is_pending_until_the_final_pass_is_spent() -> None:
    first = _record(rq4=_U, attempts=1)
    assert not first.resolved
    assert first.retryable
    assert not first.approved

    spent = _record(rq4=_U, attempts=2)
    assert spent.persistent_failure
    assert spent.resolved  # falha persistente: terminal, não aprovado
    assert not spent.approved
    assert not spent.retryable


def test_an_undetermined_rq1_with_a_decided_goal_rq_does_not_hold_back_the_prefix() -> None:
    record = _record(rq1=_U, rq4=_N, attempts=1)

    assert record.resolved  # o que decide é a RQ da meta
