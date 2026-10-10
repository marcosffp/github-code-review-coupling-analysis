"""A linha de ``candidatos_estrutura`` de um candidato medido."""

from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.models.candidate_structure_record import CandidateStructureRecord
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.structure_measures import StructureAssessment

__all__ = ["structure_record"]


def structure_record(
    repo: RepoId, language: Language, assessment: StructureAssessment, result: CriterionResult
) -> CandidateStructureRecord:
    """Medidas e veredito do critério; sem medidas (falha de clone ou extração) só o motivo."""
    measures = assessment.measures
    if measures is None:
        return CandidateStructureRecord(repo, language, False, result.detail, *(None,) * 8)
    is_python = measures.language is Language.PYTHON
    return CandidateStructureRecord(
        repo,
        language,
        result.passed,
        result.detail,
        measures.module_count,
        measures.largest_module_share,
        measures.cross_edge_share,
        measures.retained_share,
        measures.edge_coverage if is_python else None,
        None if is_python else measures.unresolved_ratio,
        measures.extraction_seconds,
        measures.diff_agreement,
    )
