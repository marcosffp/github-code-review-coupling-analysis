"""Avaliação de um candidato pelo funil: o veredito, o motivo e todas as contagens medidas."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from revarq.domain.criteria.criteria_evaluator import CriteriaEvaluator
from revarq.domain.criteria.criterion import Criterion, CriterionResult
from revarq.domain.criteria.funnel_evidence import FunnelEvidence
from revarq.domain.criteria.funnel_measures import FunnelMeasures
from revarq.domain.models.candidate_record import CandidateRecord
from revarq.domain.models.funnel_record import FunnelRecord
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId

__all__ = ["FunnelEvaluation", "ObservedEvidence", "evaluate_funnel"]


class ObservedEvidence(FunnelEvidence, Protocol):
    """Evidência que também diz o que já mediu, sem fazer chamadas novas."""

    def computed_window_pr_count(self) -> int | None: ...

    def computed_measures(self) -> FunnelMeasures | None: ...


@dataclass(frozen=True, slots=True)
class FunnelEvaluation:
    """``failure`` é o primeiro critério reprovado (``None`` se o candidato foi aceito)."""

    candidate: CandidateRecord
    funnel: FunnelRecord
    failure: CriterionResult | None


def evaluate_funnel(
    repo: RepoId,
    language: Language,
    evidence: ObservedEvidence,
    criteria: Sequence[Criterion[FunnelEvidence]],
) -> FunnelEvaluation:
    """Avalia em ordem, parando no primeiro critério reprovado.

    As contagens do funil são gravadas aceitando ou rejeitando: tudo o que a avaliação chegou a
    medir vai para o ``FunnelRecord``; o que ela não mediu (porque um critério barato já
    reprovou) fica vazio.
    """
    outcome = CriteriaEvaluator(criteria).evaluate(evidence)
    failure = outcome.first_failure
    window_prs = evidence.computed_window_pr_count()
    measures = evidence.computed_measures()
    candidate = CandidateRecord(
        repo_id=repo,
        language=language,
        accepted=failure is None,
        failed_criterion=None if failure is None else failure.code,
        stable_release_count=None,
        merged_pr_total=window_prs if measures is None else measures.merged_prs,
        reviewed_pr_ratio=None if measures is None else measures.human_review_ratio,
        bot_pr_ratio=None if measures is None else measures.bot_ratio,
    )
    return FunnelEvaluation(
        candidate, FunnelRecord.of(repo, language, window_prs, measures), failure
    )
