"""Critério de estrutura de módulos e extratibilidade do candidato (protocolo 5.5 e 5.6)."""

from typing import Final, Protocol

from revarq.domain.criteria._checks import Check, at_least, at_most, combine
from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.criteria.structure_thresholds import StructureThresholds
from revarq.domain.models.language import Language
from revarq.domain.models.structure_measures import StructureAssessment, StructureMeasures

__all__ = ["STRUCTURE_CODE", "StructureCriterion", "StructureEvidence"]

STRUCTURE_CODE: Final = "estrutura"


class StructureEvidence(Protocol):
    """Evidência que o critério consulta; a implementação memoiza a medição (ela é cara).

    Qualquer ``RepositoryEvidence`` que ganhe este método satisfaz o protocolo e deixa o
    ``StructureCriterion`` entrar na cadeia de critérios.
    """

    def structure(self) -> StructureAssessment: ...


class StructureCriterion:
    """Último critério da cadeia: só roda para quem passou nos filtros baratos.

    Reprova se não foi possível medir (falha de clone, layout ou extração) ou se qualquer limite
    falha. O limite de arestas de saída vale só para Python e o de não resolvidos só para
    TypeScript.
    """

    code: str = STRUCTURE_CODE

    def __init__(self, thresholds: StructureThresholds | None = None) -> None:
        self._thresholds = thresholds or StructureThresholds()

    def evaluate(self, evidence: StructureEvidence) -> CriterionResult:
        assessment = evidence.structure()
        if assessment.measures is None:
            return CriterionResult(self.code, False, f"extraction failed: {assessment.failure}")
        return combine(self.code, _checks(assessment.measures, self._thresholds))


def _checks(measures: StructureMeasures, limits: StructureThresholds) -> list[Check]:
    checks = [
        at_least("module_count", measures.module_count, limits.min_modules),
        at_most("module_count", measures.module_count, limits.max_modules),
        at_most("largest_module_share", measures.largest_module_share, limits.max_module_share),
        at_least("cross_edge_share", measures.cross_edge_share, limits.min_cross_edge_share),
        at_least("retained_share", measures.retained_share, limits.min_retained_share),
        at_most("extraction_seconds", measures.extraction_seconds, limits.max_extraction_seconds),
        at_least("diff_agreement", measures.diff_agreement, limits.min_diff_agreement),
    ]
    if measures.language is Language.PYTHON:
        checks.append(at_least("edge_coverage", measures.edge_coverage, limits.min_edge_coverage))
    else:
        checks.append(_unresolved_check(measures, limits.max_unresolved_ratio))
    return checks


def _unresolved_check(measures: StructureMeasures, maximum: float) -> Check:
    ratio = measures.unresolved_ratio
    if ratio is None:
        detail = f"unresolved_ratio: {measures.unresolved_imports} unresolved, 0 measured edges"
        return Check(False, detail)
    return at_most("unresolved_ratio", ratio, maximum)
