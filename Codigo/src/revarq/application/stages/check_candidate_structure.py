"""Etapa ``check-repo`` (modo protocolo): estrutura e extratibilidade do candidato (5.5 e 5.6).

Componente autônomo: recebe a sonda de um candidato que o funil aceitou, mede, grava a linha de
``candidatos_estrutura`` e devolve o veredito do critério. Quem percorre a lista embaralhada
chama ``check`` como último critério e, se ``passed`` for falso, grava a rejeição com o código e
o detalhe devolvidos.
"""

from dataclasses import dataclass
from typing import Final, Protocol

from revarq.application.selection.structure_probe import StructureProbe
from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.criteria.structure_criterion import StructureCriterion
from revarq.domain.models.candidate_structure_record import CandidateStructureRecord
from revarq.domain.models.language import Language
from revarq.domain.models.structure_measures import StructureAssessment
from revarq.ports.run_logger import RunLogger
from revarq.ports.storage import RecordWriter

__all__ = [
    "STAGE",
    "CandidateStructureVerdict",
    "CheckCandidateStructure",
    "ProbeEvidence",
    "StructureAssessor",
]

STAGE: Final = "check-repo"


class StructureAssessor(Protocol):
    def assess(self, probe: StructureProbe) -> StructureAssessment: ...


class ProbeEvidence:
    """Evidência estrutural de uma sonda, medida uma só vez (a medição clona e extrai)."""

    def __init__(self, assessor: StructureAssessor, probe: StructureProbe) -> None:
        self._assessor = assessor
        self._probe = probe
        self._assessment: StructureAssessment | None = None

    def structure(self) -> StructureAssessment:
        if self._assessment is None:
            self._assessment = self._assessor.assess(self._probe)
        return self._assessment


@dataclass(frozen=True, slots=True)
class CandidateStructureVerdict:
    """A linha gravada e o resultado do critério, de onde sai o motivo da rejeição."""

    record: CandidateStructureRecord
    result: CriterionResult

    @property
    def passed(self) -> bool:
        return self.result.passed


class CheckCandidateStructure:
    """Aplica o critério de estrutura a um candidato e grava ``candidatos_estrutura``.

    A linha do candidato é substituída a cada checagem, então repetir a chamada é idempotente.
    """

    def __init__(
        self,
        *,
        assessor: StructureAssessor,
        criterion: StructureCriterion,
        writer: RecordWriter[CandidateStructureRecord],
        logger: RunLogger,
    ) -> None:
        self._assessor = assessor
        self._criterion = criterion
        self._writer = writer
        self._logger = logger

    def check(self, probe: StructureProbe) -> CandidateStructureVerdict:
        evidence = ProbeEvidence(self._assessor, probe)
        result = self._criterion.evaluate(evidence)
        record = _record(probe, evidence.structure(), result)
        repo = probe.repo
        self._writer.replace_matching(lambda row: row.repo_id == repo, [record])
        if not result.passed:
            self._logger.failure(repo.value, f"{result.code}: {result.detail}")
        return CandidateStructureVerdict(record, result)


def _record(
    probe: StructureProbe, assessment: StructureAssessment, result: CriterionResult
) -> CandidateStructureRecord:
    measures = assessment.measures
    if measures is None:
        return CandidateStructureRecord(
            probe.repo, probe.language, False, result.detail, *(None,) * 8
        )
    is_python = measures.language is Language.PYTHON
    return CandidateStructureRecord(
        probe.repo,
        probe.language,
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
