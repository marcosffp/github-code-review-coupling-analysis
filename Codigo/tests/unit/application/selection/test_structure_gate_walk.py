from collections.abc import Mapping

import pytest

from revarq.application.selection.funnel_criteria import funnel_criteria
from revarq.application.selection.funnel_evaluation import FunnelEvaluation, evaluate_funnel
from revarq.application.selection.shuffled_walk import ShuffledWalk, WalkStores, walk_order
from revarq.application.stage_options import StageOptions
from revarq.domain.criteria.funnel_thresholds import FunnelThresholds
from revarq.domain.errors import ConfigurationError
from revarq.domain.models.candidate_record import CandidateRecord
from revarq.domain.models.candidate_structure_record import CandidateStructureRecord
from revarq.domain.models.funnel_record import FunnelRecord
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.rejection_record import RejectionRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.structure_measures import StructureAssessment
from revarq.domain.sampling.seeded_sampler import SeededSampler
from tests.fakes.fake_funnel_evidence import FakeFunnelEvidence
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.structure_builders import structure_measures
from tests.fakes.synchronized_ports import SharedPorts, synchronized_reader, synchronized_writer

_CRITERIA = funnel_criteria(FunnelThresholds())
_MEMBERS = (Member.P1, Member.P2)


class _Run:
    """Percurso com o funil real e a evidência falsa: só a estrutura dos ``weak`` reprova."""

    def __init__(self, weak: frozenset[RepoId]) -> None:
        self.weak = weak
        self.broken_toolchain = False
        self.ports = SharedPorts()
        self.candidates: InMemoryRecords[CandidateRecord] = InMemoryRecords()
        self.funnel: InMemoryRecords[FunnelRecord] = InMemoryRecords()
        self.structure: InMemoryRecords[CandidateStructureRecord] = InMemoryRecords()
        self.rejections: InMemoryRecords[RejectionRecord] = InMemoryRecords()
        self.rosters = {member: InMemoryRecords[RepositoryRecord]() for member in _MEMBERS}
        self.lists: list[Mapping[Language, tuple[RepoId, ...]]] = [
            {
                language: tuple(RepoId("acme", f"{language.value[:2]}-{n:02d}") for n in range(12))
                for language in Language
            }
        ]

    def walk(self, target: int) -> ShuffledWalk:
        stores = WalkStores(
            candidates=synchronized_writer(self.candidates),
            candidate_reader=synchronized_reader(self.candidates),
            funnel=synchronized_writer(self.funnel),
            structure=synchronized_writer(self.structure),
            rejections=synchronized_writer(self.rejections),
            repositories={m: synchronized_writer(self.rosters[m]) for m in _MEMBERS},
        )
        return ShuffledWalk(
            lambda: self.lists,
            self._evaluate,
            stores,
            SeededSampler(42),
            self.ports.progress,
            self.ports.logger,
            target=target,
            members=_MEMBERS,
        )

    def _evaluate(self, repo: RepoId, language: Language) -> FunnelEvaluation:
        if self.broken_toolchain:
            raise ConfigurationError("falha de ambiente na extração")
        measures = (
            structure_measures(language, module_count=3, retained_modules=3)
            if repo in self.weak
            else structure_measures(language)
        )
        evidence = FakeFunnelEvidence(assessment=StructureAssessment(measures))
        return evaluate_funnel(repo, language, evidence, _CRITERIA)

    def roster(self) -> list[RepositoryRecord]:
        return [r for member in _MEMBERS for r in self.rosters[member].read_all()]


def _weak_in_the_walk() -> frozenset[RepoId]:
    order = walk_order(_Run(frozenset()).lists, Language.PYTHON, SeededSampler(42))
    return frozenset({order[0], order[2]})


def test_a_structure_failure_is_rejected_and_the_walk_goes_on() -> None:
    weak = _weak_in_the_walk()
    run = _Run(weak)

    summary = run.walk(3).run(StageOptions())

    assert not summary.has_failures
    rejected = {r.repo_id: r for r in run.rejections.read_all()}
    assert {r for r in rejected if r.name.startswith("py")} == weak
    for repo in weak:
        assert (rejected[repo].criterion, rejected[repo].value) == ("estrutura", "3")
        assert rejected[repo].threshold == ">= 8"
    rows = {row.repo_id: row for row in run.structure.read_all()}
    assert not rows[next(iter(weak))].passed
    python = [r for r in run.roster() if r.language is Language.PYTHON]
    assert len(python) == 3
    assert weak.isdisjoint(r.repo_id for r in python)
    assert all(rows[r.repo_id].passed for r in python)


def test_the_structure_gate_gives_the_same_result_with_one_or_four_jobs() -> None:
    weak = _weak_in_the_walk()
    serial, parallel = _Run(weak), _Run(weak)

    serial.walk(4).run(StageOptions(jobs=1))
    parallel.walk(4).run(StageOptions(jobs=4))

    assert sorted(serial.roster(), key=str) == sorted(parallel.roster(), key=str)
    assert sorted(serial.rejections.read_all(), key=str) == sorted(
        parallel.rejections.read_all(), key=str
    )
    assert sorted(serial.structure.read_all(), key=str) == sorted(
        parallel.structure.read_all(), key=str
    )


def test_a_toolchain_failure_stops_the_walk_without_recording_any_verdict() -> None:
    run = _Run(frozenset())
    run.broken_toolchain = True

    with pytest.raises(ConfigurationError, match="ambiente"):
        run.walk(3).run(StageOptions())

    assert run.candidates.read_all() == []
    assert run.rejections.read_all() == []
    assert run.structure.read_all() == []
