from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import pytest

from revarq.application.selection.funnel_evaluation import FunnelEvaluation
from revarq.application.selection.shuffled_walk import ShuffledWalk, WalkStores, walk_order
from revarq.application.stage_options import StageOptions
from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.errors import (
    ContractViolation,
    ListExhausted,
    RepositoryUnavailable,
    TransientError,
)
from revarq.domain.models.candidate_record import CandidateRecord
from revarq.domain.models.candidate_structure_record import CandidateStructureRecord
from revarq.domain.models.funnel_record import FunnelRecord
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.rejection_record import RejectionRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.sampling.seeded_sampler import SeededSampler
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.synchronized_ports import (
    SharedPorts,
    synchronized_reader,
    synchronized_writer,
)

type _Lists = list[Mapping[Language, tuple[RepoId, ...]]]


def _repo(language: Language, number: int) -> RepoId:
    return RepoId("acme", f"{language.value[:2]}-{number:02d}")


def _version(count: int, start: int = 1) -> Mapping[Language, tuple[RepoId, ...]]:
    return {
        language: tuple(_repo(language, number) for number in range(start, start + count))
        for language in Language
    }


@dataclass
class _Harness:
    lists: _Lists
    target: int = 3
    members: Sequence[Member] = (Member.P1, Member.P2)
    verdicts: dict[RepoId, str] = field(default_factory=dict)  # código que reprova; ausente aceita
    failing: dict[RepoId, Exception] = field(default_factory=dict)
    seed: int = 42
    batch_factor: int = 1
    preload: object = None
    evaluated: list[RepoId] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.ports = SharedPorts()
        self.candidates: InMemoryRecords[CandidateRecord] = InMemoryRecords()
        self.funnel: InMemoryRecords[FunnelRecord] = InMemoryRecords()
        self.structure: InMemoryRecords[CandidateStructureRecord] = InMemoryRecords()
        self.rejections: InMemoryRecords[RejectionRecord] = InMemoryRecords()
        self.rosters = {
            member: InMemoryRecords[RepositoryRecord]() for member in (*Member, *self.members)
        }
        self.build()

    def build(self) -> None:
        stores = WalkStores(
            candidates=synchronized_writer(self.candidates),
            candidate_reader=synchronized_reader(self.candidates),
            funnel=synchronized_writer(self.funnel),
            structure=synchronized_writer(self.structure),
            rejections=synchronized_writer(self.rejections),
            repositories={m: synchronized_writer(self.rosters[m]) for m in self.members},
        )
        self.walk = ShuffledWalk(
            lambda: self.lists,
            self._evaluate,
            stores,
            SeededSampler(self.seed),
            self.ports.progress,
            self.ports.logger,
            target=self.target,
            members=self.members,
            batch_factor=self.batch_factor,
            preload=self.preload,  # type: ignore[arg-type]
        )

    def _evaluate(self, repo: RepoId, language: Language) -> FunnelEvaluation:
        self.evaluated.append(repo)
        error = self.failing.get(repo)
        if error is not None:
            raise error
        code = self.verdicts.get(repo)
        failure = None if code is None else CriterionResult(code, False, "detail", "0.5", "< 0.2")
        candidate = CandidateRecord(repo, language, code is None, code, None, 1500, None, None)
        return FunnelEvaluation(candidate, FunnelRecord(repo, language, 1500), failure)

    def run(self, **options: object) -> object:
        return self.walk.run(StageOptions(**options))  # type: ignore[arg-type]

    def roster(self, member: Member) -> list[RepositoryRecord]:
        return self.rosters[member].read_all()

    def accepted(self, language: Language) -> list[RepoId]:
        found = [
            record
            for member in self.members
            for record in self.roster(member)
            if record.language is language
        ]
        return [record.repo_id for record in sorted(found, key=lambda r: r.draw_position or 0)]


def test_the_walk_order_is_the_seeded_shuffle_of_the_sorted_list() -> None:
    lists: _Lists = [_version(10)]
    expected = (
        SeededSampler(42).derive("candidates:python").sample(list(lists[0][Language.PYTHON]), 10)
    )

    assert list(walk_order(lists, Language.PYTHON, SeededSampler(42))) == expected
    assert walk_order(lists, Language.PYTHON, SeededSampler(42)) == walk_order(
        [{lang: tuple(reversed(repos)) for lang, repos in lists[0].items()}],
        Language.PYTHON,
        SeededSampler(42),
    )
    assert walk_order(lists, Language.PYTHON, SeededSampler(7)) != walk_order(
        lists, Language.PYTHON, SeededSampler(42)
    )


def test_the_walk_stops_at_the_target_per_language() -> None:
    harness = _Harness([_version(10)], target=3)

    harness.run()

    for language in Language:
        assert len(harness.accepted(language)) == 3
    assert len(harness.evaluated) == 6
    order = walk_order(harness.lists, Language.PYTHON, SeededSampler(42))
    assert harness.accepted(Language.PYTHON) == list(order[:3])


def test_rejections_carry_reason_value_threshold_and_walk_position() -> None:
    lists: _Lists = [_version(10)]
    order = walk_order(lists, Language.PYTHON, SeededSampler(42))
    harness = _Harness(lists, target=2, verdicts={order[0]: "R2", order[2]: "A3"})

    harness.run()

    rejected = {r.repo_id: r for r in harness.rejections.read_all()}
    assert rejected[order[0]] == RejectionRecord(order[0], Language.PYTHON, "R2", "0.5", "< 0.2", 1)
    assert rejected[order[2]].criterion == "A3"
    assert rejected[order[2]].position == 3
    assert harness.accepted(Language.PYTHON) == [order[1], order[3]]
    funnel_repos = {record.repo_id for record in harness.funnel.read_all()}
    assert set(order[:4]) <= funnel_repos  # o funil também grava os rejeitados


def test_terminal_errors_become_rejections_and_do_not_fail_the_walk() -> None:
    lists: _Lists = [_version(6)]
    order = walk_order(lists, Language.TYPESCRIPT, SeededSampler(42))
    harness = _Harness(
        lists,
        target=2,
        failing={order[0]: RepositoryUnavailable("gone"), order[1]: ContractViolation("bad")},
    )

    summary = harness.run()

    assert not summary.has_failures  # type: ignore[attr-defined]
    codes = {r.repo_id: r.criterion for r in harness.rejections.read_all()}
    assert codes[order[0]] == "INDISPONIVEL"
    assert codes[order[1]] == "ERRO_DADOS"
    assert harness.accepted(Language.TYPESCRIPT) == [order[2], order[3]]


def test_a_transient_error_fails_the_unit_and_writes_no_roster() -> None:
    lists: _Lists = [_version(6)]
    order = walk_order(lists, Language.TYPESCRIPT, SeededSampler(42))
    harness = _Harness(lists, target=2, failing={order[0]: TransientError("rate limit")})

    summary = harness.run()

    assert summary.has_failures  # type: ignore[attr-defined]
    assert all(not harness.roster(member) for member in harness.members)


def test_a_list_that_ends_before_the_target_exits_with_orientation() -> None:
    harness = _Harness(
        [_version(4)], target=3, verdicts={_repo(Language.PYTHON, n): "R1" for n in range(1, 4)}
    )

    with pytest.raises(ListExhausted, match=r"python: \d accepted of 3.*list_dates"):
        harness.run()

    assert all(not harness.roster(member) for member in harness.members)
    assert len(harness.candidates.read_all()) == 7  # o que foi avaliado fica gravado


def test_a_rerun_resumes_without_reevaluating_or_reshuffling() -> None:
    harness = _Harness([_version(10)], target=3)
    harness.run()
    first = {m: harness.roster(m) for m in harness.members}
    evaluated = len(harness.evaluated)

    harness.run()

    assert len(harness.evaluated) == evaluated
    assert {m: harness.roster(m) for m in harness.members} == first


def test_force_reevaluates_the_walked_candidates() -> None:
    harness = _Harness([_version(10)], target=3)
    harness.run()

    harness.run(force=True)

    assert len(harness.evaluated) == 12


def test_a_new_list_version_continues_in_order_after_the_evaluated_ones() -> None:
    first_version = _version(4)
    rejected = {_repo(Language.PYTHON, n): "R1" for n in range(1, 4)}
    harness = _Harness([first_version], target=3, verdicts=dict(rejected))
    with pytest.raises(ListExhausted):
        harness.run()
    evaluated_before = list(harness.evaluated)
    before = walk_order([first_version], Language.PYTHON, SeededSampler(42))

    harness.lists = [first_version, _version(6, start=5)]
    harness.run()

    after = walk_order(harness.lists, Language.PYTHON, SeededSampler(42))
    assert after[:4] == before  # o que já foi avaliado não é reembaralhado
    assert len(after) == 10
    assert harness.evaluated[len(evaluated_before) :] == list(after[4:6])  # só 2 novos faltavam
    assert len(harness.accepted(Language.PYTHON)) == 3
    accepted_old = [repo for repo in before if repo not in rejected]
    assert harness.accepted(Language.PYTHON) == [*accepted_old, *after[4:6]]


@pytest.mark.parametrize(
    ("members", "per_language"),
    [
        ((Member.P1, Member.P2), [4, 3]),
        ((Member.P1, Member.P2, Member.P3), [3, 2, 2]),
        (tuple(Member), [2, 1, 1, 1, 1, 1]),
    ],
)
def test_accepted_repositories_are_dealt_round_robin_per_language(
    members: tuple[Member, ...], per_language: list[int]
) -> None:
    harness = _Harness([_version(20)], target=7, members=members)

    harness.run()

    for language in Language:
        counts = [
            len([r for r in harness.roster(member) if r.language is language]) for member in members
        ]
        assert counts == per_language  # cada linguagem recomeça pelo primeiro integrante
    everyone = [r for member in members for r in harness.roster(member)]
    assert len(everyone) == 14
    assert {r.status.value for r in everyone} == {"titular"}
    assert all(r.member in members for r in everyone)


def test_draw_position_is_the_walk_position() -> None:
    lists: _Lists = [_version(10)]
    order = walk_order(lists, Language.PYTHON, SeededSampler(42))
    harness = _Harness(lists, target=2, verdicts={order[0]: "R1"})

    harness.run()

    positions = {
        r.repo_id: r.draw_position
        for member in harness.members
        for r in harness.roster(member)
        if r.language is Language.PYTHON
    }
    assert positions == {order[1]: 2, order[2]: 3}


def test_the_result_does_not_depend_on_the_number_of_jobs() -> None:
    lists: _Lists = [_version(20)]
    order = walk_order(lists, Language.PYTHON, SeededSampler(42))
    verdicts = {order[index]: "R3" for index in (0, 2, 3, 6)}
    serial = _Harness(lists, target=5, verdicts=dict(verdicts))
    parallel = _Harness(lists, target=5, verdicts=dict(verdicts))

    serial.run(jobs=1)
    parallel.run(jobs=4)

    for member in serial.members:
        assert serial.roster(member) == parallel.roster(member)
    assert sorted(serial.evaluated, key=str) == sorted(parallel.evaluated, key=str)
    assert sorted(serial.rejections.read_all(), key=str) == sorted(
        parallel.rejections.read_all(), key=str
    )
    assert serial.ports.progress_snapshot() == parallel.ports.progress_snapshot()


def test_only_evaluates_the_chosen_repositories_and_skips_the_roster() -> None:
    harness = _Harness([_version(10)], target=3)
    chosen = _repo(Language.PYTHON, 5)

    harness.run(only=frozenset({chosen}))

    assert harness.evaluated == [chosen]
    assert all(not harness.roster(member) for member in harness.members)


def test_the_target_must_be_positive() -> None:
    with pytest.raises(ContractViolation):
        _Harness([_version(3)], target=0)


def _rejecting_first(lists: _Lists, count: int, codes: Sequence[str]) -> dict[RepoId, str]:
    verdicts: dict[RepoId, str] = {}
    for language in Language:
        order = walk_order(lists, language, SeededSampler(42))
        for index, repo in enumerate(order[:count]):
            verdicts[repo] = codes[index % len(codes)]
    return verdicts


def test_every_hundred_candidates_the_walk_logs_the_top_rejections_and_the_accepted() -> None:
    lists: _Lists = [_version(150)]
    verdicts = _rejecting_first(lists, 110, ["R1", "R1", "R1", "A4"])
    harness = _Harness(lists, target=1, verdicts=verdicts)

    harness.run()

    summaries = [m for m in harness.ports.inner_logger.infos if m.startswith("python: 100")]
    assert summaries == ["python: 100 evaluated, 0 accepted; top rejections: R1=75, A4=25"]
    assert not harness.ports.inner_logger.warnings


def test_the_walk_warns_once_when_500_candidates_pass_without_an_accepted() -> None:
    lists: _Lists = [_version(520)]
    verdicts = _rejecting_first(lists, 520, ["R1", "R1", "M1"])
    harness = _Harness(lists, target=1, verdicts=verdicts)

    with pytest.raises(ListExhausted):
        harness.run()

    warnings = [m for m in harness.ports.inner_logger.warnings if m.startswith("python:")]
    assert len(warnings) == 1
    assert "none accepted" in warnings[0]
    assert "R1" in warnings[0]


@pytest.mark.parametrize(("jobs", "factor"), [(1, 1), (4, 4), (8, 8)])
def test_the_result_is_the_same_for_any_jobs_and_batch_factor(jobs: int, factor: int) -> None:
    lists: _Lists = [_version(30)]
    order = walk_order(lists, Language.PYTHON, SeededSampler(42))
    verdicts = {order[index]: "R3" for index in (0, 2, 3, 6, 7, 9)}
    reference = _Harness(lists, target=5, verdicts=dict(verdicts), batch_factor=1)
    other = _Harness(lists, target=5, verdicts=dict(verdicts), batch_factor=factor)

    reference.run(jobs=1)
    other.run(jobs=jobs)

    for member in reference.members:
        assert reference.roster(member) == other.roster(member)
    assert sorted(reference.candidates.read_all(), key=str) == sorted(
        other.candidates.read_all(), key=str
    )
    assert sorted(reference.rejections.read_all(), key=str) == sorted(
        other.rejections.read_all(), key=str
    )
    assert reference.ports.progress_snapshot() == other.ports.progress_snapshot()
    assert sorted(reference.funnel.read_all(), key=str) == sorted(other.funnel.read_all(), key=str)


def test_candidates_evaluated_beyond_the_stop_are_discarded_and_not_checkpointed() -> None:
    harness = _Harness([_version(30)], target=2, batch_factor=4)

    harness.run(jobs=4)

    assert len(harness.evaluated) > 4  # avaliou mais do que o necessário
    assert len(harness.candidates.read_all()) == 4  # mas só gravou até a meta, por linguagem
    done = [unit for _, unit, status, _ in harness.ports.progress_snapshot() if status == "ok"]
    assert len(done) == 4


def test_the_walk_preloads_each_batch_once_before_evaluating_it() -> None:
    harness = _Harness([_version(10)], target=2)
    batches: list[list[RepoId]] = []
    seen_before: list[int] = []

    def preload(repos: Sequence[RepoId]) -> None:
        batches.append(list(repos))
        seen_before.append(len(harness.evaluated))

    harness.preload = preload
    harness.build()

    harness.run()

    assert batches
    assert all(len(batch) == len(set(batch)) for batch in batches)
    flat = [repo for batch in batches for repo in batch]
    assert sorted(flat, key=str) == sorted(harness.evaluated, key=str)
    assert seen_before[0] == 0
