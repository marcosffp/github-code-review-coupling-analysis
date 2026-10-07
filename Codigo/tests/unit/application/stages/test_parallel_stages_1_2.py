"""Etapas 1 e 2 com ``jobs`` > 1: mesma saída da execução em série e trabalho simultâneo."""

import threading
from collections.abc import Callable
from dataclasses import replace

import pytest

from revarq.application.selection.github_evidence import GitHubEvidence
from revarq.application.selection.selection_criteria import selection_criteria
from revarq.application.stage_options import StageOptions
from revarq.application.stages.collect_releases import CollectReleases
from revarq.application.stages.select_repositories import EvaluateCandidates
from revarq.application.unit_of_work import RunSummary
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.repository_evidence import RepositoryEvidence
from revarq.domain.eligibility.author_is_human import AuthorIsHuman
from revarq.domain.eligibility.has_human_reviewer import HasHumanReviewer
from revarq.domain.eligibility.merged_into_branch import MergedIntoBranch
from revarq.domain.eligibility.pull_request_eligibility import PullRequestEligibility
from revarq.domain.eligibility.touches_production_code import TouchesProductionCode
from revarq.domain.errors import TransientError
from revarq.domain.models.candidate_record import CandidateRecord
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.models.tag import Tag
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.production_files import production_files_for
from revarq.domain.rules.release_selector import ReleaseSelector
from revarq.domain.rules.stable_tag_policy import StableTagPolicy
from revarq.ports.release_source import ReleaseSource
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_github import (
    FakePullRequestSource,
    FakeReleaseSource,
    FakeRepositoryInfo,
    FakeRepositorySearch,
)
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.scenario import NOW, Scenario
from tests.fakes.synchronized_ports import (
    SharedPorts,
    synchronized_reader,
    synchronized_writer,
)

_THRESHOLDS = AcceptanceThresholds()
_REPOS = [RepoId("acme", f"repo-{number}") for number in range(8)]
_RELEASES = 6
_BARRIER_TIMEOUT = 5.0


def _is_poor(repo: RepoId) -> bool:
    """Os repositórios de número ímpar têm poucas estrelas e reprovam em C3."""
    return int(repo.name.rsplit("-", 1)[1]) % 2 == 1


class _World:
    """Vários repositórios falsos com o mesmo cenário, uns aprovados e uns reprovados."""

    def __init__(self) -> None:
        good, poor = Scenario(), Scenario(stars=10)
        scenarios = {repo: poor if _is_poor(repo) else good for repo in _REPOS}
        self.search = FakeRepositorySearch({Language.PYTHON: _REPOS})
        self.info = FakeRepositoryInfo(
            {repo: replace(sc.metadata, repo_id=repo) for repo, sc in scenarios.items()},
            dict.fromkeys(_REPOS, 200),
        )
        self.releases = FakeReleaseSource({repo: sc.tags for repo, sc in scenarios.items()})
        self.pull_requests = FakePullRequestSource(
            {repo: sc.pull_requests for repo, sc in scenarios.items()}
        )

    def evidence(self, repo: RepoId, language: Language) -> RepositoryEvidence:
        bots = BotDetector()
        eligibility = PullRequestEligibility(
            [
                MergedIntoBranch("main"),
                AuthorIsHuman(bots),
                HasHumanReviewer(bots),
                TouchesProductionCode(production_files_for(language)),
            ]
        )
        return GitHubEvidence(
            repo=repo,
            info=self.info,
            releases=self.releases,
            pull_requests=self.pull_requests,
            clock=FakeClock(NOW),
            bots=bots,
            tag_policy=StableTagPolicy(),
            release_count=_RELEASES,
            eligibility=eligibility,
            thresholds=_THRESHOLDS,
        )


class _Evaluation:
    def __init__(self, evidence: Callable[[RepoId, Language], RepositoryEvidence]) -> None:
        self.candidates: InMemoryRecords[CandidateRecord] = InMemoryRecords()
        self.shared = SharedPorts()
        self.stage = EvaluateCandidates(
            search=FakeRepositorySearch({Language.PYTHON: _REPOS}),
            evidence_factory=evidence,
            criteria_for=lambda language: selection_criteria(_THRESHOLDS, language),
            writer=synchronized_writer(self.candidates),
            progress=self.shared.progress,
            logger=self.shared.logger,
            min_stars=_THRESHOLDS.min_stars,
            search_limit=100,
        )

    def records(self) -> list[CandidateRecord]:
        return sorted(self.candidates.read_all(), key=lambda record: record.repo_id.value)


def _evaluate(jobs: int) -> tuple[RunSummary, _Evaluation]:
    evaluation = _Evaluation(_World().evidence)
    return evaluation.stage.run(StageOptions(jobs=jobs)), evaluation


def test_stage_1_with_four_jobs_matches_the_serial_run() -> None:
    serial_summary, serial = _evaluate(1)
    parallel_summary, parallel = _evaluate(4)

    assert parallel_summary == serial_summary
    assert len(parallel_summary.completed) == len(_REPOS)
    assert parallel.records() == serial.records()
    assert parallel.shared.progress_snapshot() == serial.shared.progress_snapshot()
    assert {record.accepted for record in parallel.records()} == {True, False}


def test_stage_1_summary_follows_the_input_order() -> None:
    summary, _ = _evaluate(4)

    assert summary.completed == tuple(f"python:{repo}" for repo in _REPOS)


def test_stage_1_evaluates_candidates_at_the_same_time() -> None:
    world = _World()
    barrier = threading.Barrier(3, timeout=_BARRIER_TIMEOUT)

    def meeting(repo: RepoId, language: Language) -> RepositoryEvidence:
        barrier.wait()  # só passa se três candidatos estiverem aqui ao mesmo tempo
        return world.evidence(repo, language)

    evaluation = _Evaluation(meeting)
    only = frozenset(_REPOS[:3])

    summary = evaluation.stage.run(StageOptions(only=only, jobs=3))

    assert len(summary.completed) == 3


def test_stage_1_failing_candidate_does_not_stop_the_others() -> None:
    world = _World()

    def flaky(repo: RepoId, language: Language) -> RepositoryEvidence:
        if repo == _REPOS[2]:
            raise TransientError("HTTP 502")
        return world.evidence(repo, language)

    evaluation = _Evaluation(flaky)

    summary = evaluation.stage.run(StageOptions(jobs=4))

    assert summary.failed == (f"python:{_REPOS[2]}",)
    assert len(summary.completed) == len(_REPOS) - 1
    assert len(evaluation.records()) == len(_REPOS) - 1


class _CollectReleases:
    def __init__(self, source: ReleaseSource | None = None) -> None:
        self.tags: dict[RepoId, list[Tag]] = {repo: Scenario().tags for repo in _REPOS}
        self.tags[_REPOS[5]] = Scenario(stable_tags=4).tags  # poucas releases: a unidade falha
        self.roster = InMemoryRecords(
            RepositoryRecord(repo, Member.P1, Language.PYTHON, RepositoryStatus.STARTER)
            for repo in _REPOS
        )
        self.releases: InMemoryRecords[ReleaseRecord] = InMemoryRecords()
        self.shared = SharedPorts()
        self.stage = CollectReleases(
            roster_reader=synchronized_reader(self.roster),
            release_source=source or FakeReleaseSource(self.tags),
            selector=ReleaseSelector(StableTagPolicy(), _RELEASES),
            release_count=_RELEASES,
            writer=synchronized_writer(self.releases),
            progress=self.shared.progress,
            logger=self.shared.logger,
        )

    def records(self) -> list[ReleaseRecord]:
        return sorted(
            self.releases.read_all(),
            key=lambda record: (record.repo_id.value, record.release_index),
        )


def _collect(jobs: int) -> tuple[RunSummary, _CollectReleases]:
    collection = _CollectReleases()
    return collection.stage.run(StageOptions(jobs=jobs)), collection


def test_stage_2_with_four_jobs_matches_the_serial_run() -> None:
    serial_summary, serial = _collect(1)
    parallel_summary, parallel = _collect(4)

    assert parallel_summary == serial_summary
    assert parallel_summary.failed == (_REPOS[5].value,)
    assert parallel.records() == serial.records()
    assert len(parallel.records()) == (len(_REPOS) - 1) * _RELEASES
    assert parallel.shared.progress_snapshot() == serial.shared.progress_snapshot()
    assert parallel.shared.failure_snapshot() == serial.shared.failure_snapshot()


class _MeetingSource:
    def __init__(self, inner: FakeReleaseSource, parties: int) -> None:
        self._inner = inner
        self._barrier = threading.Barrier(parties, timeout=_BARRIER_TIMEOUT)

    def tags(self, repo: RepoId) -> tuple[Tag, ...]:
        self._barrier.wait()  # só passa se `parties` repositórios chegarem juntos
        return self._inner.tags(repo)


@pytest.mark.parametrize("parties", [2, 4])
def test_stage_2_collects_repositories_at_the_same_time(parties: int) -> None:
    base = _CollectReleases()
    source = _MeetingSource(FakeReleaseSource(base.tags), parties)
    collection = _CollectReleases(source)
    only = frozenset(_REPOS[:parties])

    summary = collection.stage.run(StageOptions(only=only, jobs=parties))

    assert len(summary.completed) == parties
