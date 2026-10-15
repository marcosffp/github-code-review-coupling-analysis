"""Avaliação de um candidato pelo funil: o veredito, o motivo e todas as contagens medidas."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from revarq.application.selection.structure_record import structure_record
from revarq.domain.criteria.criteria_evaluator import CriteriaEvaluator
from revarq.domain.criteria.criterion import Criterion, CriterionResult
from revarq.domain.criteria.funnel_evidence import FunnelEvidence
from revarq.domain.criteria.funnel_measures import PrMeasures
from revarq.domain.criteria.structure_criterion import STRUCTURE_CODE
from revarq.domain.models.candidate_record import CandidateRecord
from revarq.domain.models.candidate_structure_record import CandidateStructureRecord
from revarq.domain.models.commit_counts import CommitCounts
from revarq.domain.models.funnel_record import FunnelRecord
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.structure_measures import StructureAssessment

__all__ = ["FunnelEvaluation", "ObservedEvidence", "evaluate_funnel"]


class ObservedEvidence(FunnelEvidence, Protocol):
    """Evidência que também diz o que já mediu, sem fazer chamadas novas."""

    def computed_window_pr_count(self) -> int | None: ...

    def computed_pr_measures(self) -> PrMeasures | None: ...

    def computed_commit_counts(self) -> CommitCounts | None: ...

    def computed_structure(self) -> StructureAssessment | None: ...


@dataclass(frozen=True, slots=True)
class FunnelEvaluation:
    """``failure`` é o primeiro critério reprovado (``None`` se o candidato foi aceito).

    ``structure`` é a linha de ``candidatos_estrutura``, só quando o candidato chegou ao último
    critério e foi medido.
    """

    candidate: CandidateRecord
    funnel: FunnelRecord
    failure: CriterionResult | None
    structure: CandidateStructureRecord | None = None


def evaluate_funnel(
    repo: RepoId,
    language: Language,
    evidence: ObservedEvidence,
    criteria: Sequence[Criterion[FunnelEvidence]],
) -> FunnelEvaluation:
    """Avalia em ordem, parando no primeiro critério reprovado.

    As contagens do funil são gravadas aceitando ou rejeitando: tudo o que a avaliação chegou a
    medir vai para o ``FunnelRecord``; o que ela não mediu (porque um critério mais barato
    já reprovou, por exemplo os commits quando R1 reprova) fica vazio.
    """
    outcome = CriteriaEvaluator(criteria).evaluate(evidence)
    failure = outcome.first_failure
    window_prs = evidence.computed_window_pr_count()
    measures = evidence.computed_pr_measures()
    commits = evidence.computed_commit_counts()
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
    structure = _structure_row(repo, language, evidence, outcome.results)
    return FunnelEvaluation(
        candidate,
        FunnelRecord.of(repo, language, window_prs, measures, commits),
        failure,
        structure,
    )


def _structure_row(
    repo: RepoId,
    language: Language,
    evidence: ObservedEvidence,
    results: Sequence[CriterionResult],
) -> CandidateStructureRecord | None:
    assessment = evidence.computed_structure()
    result = next((item for item in results if item.code == STRUCTURE_CODE), None)
    if assessment is None or result is None:
        return None
    return structure_record(repo, language, assessment, result)
