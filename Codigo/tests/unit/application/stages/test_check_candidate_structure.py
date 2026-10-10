from pathlib import Path

from revarq.application.selection.structure_probe import PilotPullRequest, StructureProbe
from revarq.application.stages.check_candidate_structure import CheckCandidateStructure
from revarq.domain.criteria.structure_criterion import StructureCriterion
from revarq.domain.models.candidate_structure_record import CandidateStructureRecord
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.structure_measures import StructureAssessment
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.structure_builders import structure_measures

REPO = RepoId("o", "r")
SHA = Sha("a" * 40)


class _Assessor:
    def __init__(self, assessment: StructureAssessment) -> None:
        self.assessment = assessment
        self.calls = 0

    def assess(self, probe: StructureProbe) -> StructureAssessment:
        self.calls += 1
        return self.assessment


def _stage(
    assessment: StructureAssessment,
) -> tuple[CheckCandidateStructure, InMemoryRecords[CandidateStructureRecord], FakeRunLogger]:
    records: InMemoryRecords[CandidateStructureRecord] = InMemoryRecords()
    logger = FakeRunLogger()
    stage = CheckCandidateStructure(
        assessor=_Assessor(assessment),
        criterion=StructureCriterion(),
        writer=records,
        logger=logger,
    )
    return stage, records, logger


def _probe(language: Language = Language.PYTHON) -> StructureProbe:
    pr = PilotPullRequest(SHA, SHA, frozenset({"a.py"}))
    return StructureProbe(REPO, language, SHA, SHA, (pr,))


def test_a_passing_candidate_is_recorded_with_its_measures(tmp_path: Path) -> None:
    stage, records, logger = _stage(StructureAssessment(structure_measures()))

    verdict = stage.check(_probe())

    assert verdict.passed is True
    [row] = records.read_all()
    assert (row.passed, row.module_count, row.unresolved_ratio) == (True, 10, None)
    assert row.edge_coverage == 1.0
    assert logger.failures == []


def test_a_typescript_candidate_records_the_unresolved_ratio_not_the_coverage() -> None:
    measures = structure_measures(Language.TYPESCRIPT)
    stage, records, _ = _stage(StructureAssessment(measures))

    stage.check(_probe(Language.TYPESCRIPT))

    [row] = records.read_all()
    assert (row.edge_coverage, row.unresolved_ratio) == (None, 0.1)


def test_a_failing_candidate_returns_the_reason_and_logs_it() -> None:
    stage, records, logger = _stage(
        StructureAssessment(structure_measures(module_count=3, retained_modules=3))
    )

    verdict = stage.check(_probe())

    assert verdict.passed is False
    assert verdict.result.code == "estrutura"
    assert "module_count=3 < 8" in verdict.result.detail
    assert records.read_all()[0].passed is False
    assert logger.failures[0][0] == REPO.value


def test_a_candidate_that_could_not_be_measured_is_recorded_without_measures() -> None:
    stage, records, _ = _stage(StructureAssessment(None, "git failed"))

    verdict = stage.check(_probe())

    [row] = records.read_all()
    assert verdict.passed is False
    assert (row.passed, row.module_count, row.diff_agreement) == (False, None, None)
    assert row.detail == "extraction failed: git failed"


def test_checking_again_replaces_the_row() -> None:
    stage, records, _ = _stage(StructureAssessment(structure_measures()))

    stage.check(_probe())
    stage.check(_probe())

    assert len(records.read_all()) == 1
