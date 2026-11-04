"""Avaliação de um candidato pelo funil v1.3: custo crescente, falha técnica nunca reprova."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType

from revarq.application.funnel_v13.evidence import CandidateEvidence, StructuralMeasures
from revarq.domain.errors import (
    ContractViolation,
    PermanentError,
    RepositoryUnavailable,
    TransientError,
)
from revarq.domain.funnel.criteria import (
    ExtractionCoverage,
    evaluate_a1,
    evaluate_a2,
    evaluate_a3,
    evaluate_s1,
    evaluate_s2,
    evaluate_t1,
    evaluate_t2,
    evaluate_t5,
    evaluate_t6,
    evaluate_t7,
)
from revarq.domain.funnel.eligibility import APPROVAL_RQ, REQUIRED_CRITERIA, decide
from revarq.domain.funnel.events import StageCost
from revarq.domain.funnel.states import CriterionOutcome, CriterionState, Decision, Rq
from revarq.domain.funnel.thresholds import FunnelV13Thresholds

__all__ = ["CandidateVerdict", "evaluate_candidate"]

type _Outcomes = dict[str, CriterionOutcome]
type _PerRq = dict[Rq, _Outcomes]


@dataclass(frozen=True, slots=True)
class CandidateVerdict:
    """Critérios avaliados por RQ (A1 e S1 dependem da RQ) e a decisão de cada uma."""

    outcomes: Mapping[Rq, Mapping[str, CriterionOutcome]]
    decisions: Mapping[Rq, tuple[Decision, str | None]]
    costs: Mapping[str, StageCost] = field(default_factory=dict)
    database_id: int | None = None

    @property
    def approved(self) -> bool:
        """Aprovado = elegível à RQ da meta (``APPROVAL_RQ``, a RQ4, que implica RQ3 e RQ1)."""
        return self.decisions[APPROVAL_RQ][0] is Decision.ELEGIVEL

    @property
    def final(self) -> bool:
        """Estado final para a parada por prefixo: ``ELEGIVEL`` ou ``NAO_ELEGIVEL`` na RQ4."""
        return self.decisions[APPROVAL_RQ][0] in (Decision.ELEGIVEL, Decision.NAO_ELEGIVEL)


def evaluate_candidate(
    evidence: CandidateEvidence, thresholds: FunnelV13Thresholds
) -> CandidateVerdict:
    """Metadados (T1, T2, T5, T7), depois T6, depois PRs (A1, A3), depois estrutura (S2, S1, A2).

    Cada etapa só roda se as anteriores deixaram o candidato elegível à RQ1. Um repositório
    indisponível reprova T1; erro transitório vira ``FALHA`` do critério em curso.
    """
    per_rq: _PerRq = {rq: {} for rq in Rq}
    steps: tuple[Callable[[_PerRq], None], ...] = (
        lambda out: _universe(out, evidence, thresholds),
        lambda out: _put_all(out, evaluate_t6(evidence.merged_pr_count(), thresholds)),
        lambda out: _quality(out, evidence, thresholds),
        lambda out: _structural(out, evidence, thresholds),
    )
    first_codes = ("T1", "T6", "A1", "S2")
    for step, code in zip(steps, first_codes, strict=True):
        if per_rq[Rq.RQ1] and not _viable(per_rq[Rq.RQ1]):
            break
        if code == "S2" and evidence.merged_pr_count() < thresholds.clone_gate_merged_prs:
            break
        _guarded(step, per_rq, code)
    decisions = {rq: decide(rq, _relevant(rq, per_rq[rq])) for rq in Rq}
    return CandidateVerdict(
        MappingProxyType({rq: MappingProxyType(out) for rq, out in per_rq.items()}),
        MappingProxyType(decisions),
        database_id=_database_id(evidence, per_rq[Rq.RQ1]),
    )


def _with_reason(outcome: CriterionOutcome, measures: StructuralMeasures) -> CriterionOutcome:
    """Acrescenta o motivo da falha da medição ao critério, para ele aparecer no relatório."""
    if measures.failure is None:
        return outcome
    return replace(outcome, detail=f"{outcome.detail}: {measures.failure}")


def _kind(error: Exception) -> str:
    if isinstance(error, TransientError):
        return "transient failure"
    if isinstance(error, PermanentError):
        return "permanent failure"
    return "data failure"


def _database_id(evidence: CandidateEvidence, rq1: _Outcomes) -> int | None:
    """O id numérico do repositório (a deduplicação por ID), se os metadados foram lidos."""
    universe = rq1.get("T1")
    if universe is None or universe.state is CriterionState.FALHA:
        return None
    try:
        return evidence.metadata().database_id
    except (TransientError, PermanentError, ContractViolation):
        return None


def _viable(outcomes: _Outcomes) -> bool:
    return all(item.state is CriterionState.PASSA for item in outcomes.values())


def _relevant(rq: Rq, outcomes: _Outcomes) -> _Outcomes:
    return {code: item for code, item in outcomes.items() if code in REQUIRED_CRITERIA[rq]}


def _guarded(step: Callable[[_PerRq], None], per_rq: _PerRq, code: str) -> None:
    try:
        step(per_rq)
    except RepositoryUnavailable:
        _put_all(per_rq, evaluate_t1(is_fork=False, is_mirror=False, unavailable=True))
    except (TransientError, PermanentError, ContractViolation) as error:
        # qualquer erro técnico de um repositório (rede, consulta, dado fora do contrato, descarte
        # em excesso) é ``FALHA`` do critério em curso: é reavaliado no passe final e agrupado
        # pelo fail-fast, nunca reprova e nunca derruba a coleta por causa de um só repositório
        kind = _kind(error)
        failure = CriterionOutcome(
            code, CriterionState.FALHA, f"{kind} ({type(error).__name__}): {error}"
        )
        _put_all(per_rq, failure)


def _put_all(per_rq: _PerRq, outcome: CriterionOutcome) -> None:
    for outcomes in per_rq.values():
        outcomes[outcome.code] = outcome


def _universe(per_rq: _PerRq, evidence: CandidateEvidence, thresholds: FunnelV13Thresholds) -> None:
    meta = evidence.metadata()
    _put_all(per_rq, evaluate_t1(is_fork=meta.is_fork, is_mirror=meta.is_mirror))
    _put_all(per_rq, evaluate_t2(meta.primary_language))
    # T5 é do repositório (``pushedAt``); sem ele, o último commit da branch padrão
    _put_all(per_rq, evaluate_t5(meta.pushed_at or meta.last_commit_at, thresholds))
    # T7 usa o ``createdAt`` do mesmo payload: custo zero, antes de T6 (a consulta que gasta cota)
    _put_all(per_rq, evaluate_t7(meta.created_at, thresholds))


def _quality(per_rq: _PerRq, evidence: CandidateEvidence, thresholds: FunnelV13Thresholds) -> None:
    harvest = evidence.harvest()
    # T6 viu PRs mesclados, mas a coleta não trouxe nenhum: é defeito da coleta (outra branch,
    # consulta quebrada), não prova de que o repositório não tem autores humanos
    humans = None if harvest.total == 0 else harvest.human_authored
    for rq, outcomes in per_rq.items():
        outcomes["A1"] = evaluate_a1(rq, humans, thresholds)
    _put_all(per_rq, evaluate_a3(harvest.readable, harvest.total, thresholds))


def _structural(
    per_rq: _PerRq, evidence: CandidateEvidence, thresholds: FunnelV13Thresholds
) -> None:
    measures = evidence.structure()
    coverage = ExtractionCoverage(
        measures.production_files, measures.parsed_files, measures.edges, measures.unresolved_edges
    )
    failed = measures.failure is not None
    pair_failed = measures.pair_failure is not None
    empty = measures.production_files == 0
    for rq in (Rq.RQ2, Rq.RQ3, Rq.RQ4):
        outcomes = per_rq[rq]
        outcomes["S2"] = _with_reason(evaluate_s2(coverage, thresholds, failed=failed), measures)
        modules = measures.modules_with_instability if rq is Rq.RQ2 else measures.modules
        if empty:  # sem arquivo de produção não há estrutura a medir: nem passa, nem reprova
            modules = None
        s1 = evaluate_s1(rq, modules, measures.cross_edges, thresholds, failed=failed)
        outcomes["S1"] = _with_reason(s1, measures)
    # a falha dos 14 snapshots só afeta o A2: o S1 e o S2 do snapshot final já foram medidos
    a2 = evaluate_a2(measures.valid_pairs, thresholds, failed=failed or pair_failed)
    reason = measures.pair_failure
    if reason is not None:
        a2 = replace(a2, detail=f"{a2.detail}: {reason}")
    per_rq[Rq.RQ4]["A2"] = a2 if pair_failed else _with_reason(a2, measures)
