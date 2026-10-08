from collections.abc import Iterable
from dataclasses import replace
from datetime import datetime

from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.application.selection.draw import DrawRepositories
from revarq.application.selection.github_evidence import GitHubEvidence
from revarq.application.selection.selection_criteria import selection_criteria
from revarq.application.stage_options import StageOptions
from revarq.application.stages.select_repositories import EvaluateCandidates, SelectRepositories
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.repository_evidence import RepositoryEvidence
from revarq.domain.eligibility.author_is_human import AuthorIsHuman
from revarq.domain.eligibility.has_human_reviewer import HasHumanReviewer
from revarq.domain.eligibility.merged_into_branch import MergedIntoBranch
from revarq.domain.eligibility.pull_request_eligibility import PullRequestEligibility
from revarq.domain.eligibility.touches_production_code import TouchesProductionCode
from revarq.domain.errors import PermanentError, TransientError
from revarq.domain.models.candidate_record import CandidateRecord
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.production_files import production_files_for
from revarq.domain.rules.stable_tag_policy import StableTagPolicy
from revarq.domain.sampling.seeded_sampler import SeededSampler
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_github import (
    FakePullRequestSource,
    FakeReleaseSource,
    FakeRepositoryInfo,
    FakeRepositorySearch,
)
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.scenario import NOW, Scenario

_THRESHOLDS = AcceptanceThresholds()
_PER_LANGUAGE = 26
_TOTAL = len(Language) * _PER_LANGUAGE
_DRAW_UNIT = (DrawRepositories.STAGE, DrawRepositories.UNIT)
# 20 titulares e 4 reservas por linguagem, divididos em dois integrantes por linguagem.
_DRAWN_BY_MEMBER = {
    Member.P1: 0,
    Member.P2: 0,
    Member.P3: 12,
    Member.P4: 12,
    Member.P5: 12,
    Member.P6: 12,
}


def _repo(language: Language, number: int) -> RepoId:
    return RepoId(language.value, f"repo-{number:02d}")


class _FlakyInfo:
    """Fonte de metadados que levanta ``TransientError`` para os repositórios em ``down``."""

    def __init__(self, inner: FakeRepositoryInfo) -> None:
        self._inner = inner
        self.down: set[RepoId] = set()

    def metadata(self, repo: RepoId) -> RepositoryMetadata:
        if repo in self.down:
            raise TransientError("HTTP 502")
        return self._inner.metadata(repo)

    def merged_pull_request_count(self, repo: RepoId, since: datetime) -> int:
        return self._inner.merged_pull_request_count(repo, since)


class _World:
    """Uma busca por linguagem com 26 repositórios cada, todos com os dados do cenário padrão."""

    def __init__(self) -> None:
        self.scenario = Scenario()
        repos = {lang: [_repo(lang, n) for n in range(_PER_LANGUAGE)] for lang in Language}
        everything = [repo for group in repos.values() for repo in group]
        base = self.scenario.metadata
        metadata = {
            repo: replace(base, repo_id=repo, primary_language=language.value)
            for language, group in repos.items()
            for repo in group
        }
        self.search = FakeRepositorySearch(repos)
        self.info = _FlakyInfo(FakeRepositoryInfo(metadata, dict.fromkeys(everything, 200)))
        self.releases = FakeReleaseSource(dict.fromkeys(everything, self.scenario.tags))
        self.prs = FakePullRequestSource(dict.fromkeys(everything, self.scenario.pull_requests))
        self.candidates: InMemoryRecords[CandidateRecord] = InMemoryRecords()
        self.writers = {member: InMemoryRecords[RepositoryRecord]() for member in Member}
        progress_records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
        self.progress = RecordProgressStore(progress_records, progress_records, FakeClock())
        self.logger = FakeRunLogger()
        self.stage = self._stage()

    def evidence(self, repo: RepoId, language: Language) -> RepositoryEvidence:
        bots = BotDetector()
        eligibility = PullRequestEligibility(
            [
                MergedIntoBranch(self.scenario.branch),
                AuthorIsHuman(bots),
                HasHumanReviewer(bots),
                # Os arquivos do cenário são Python, qualquer que seja a linguagem da busca.
                TouchesProductionCode(production_files_for(Language.PYTHON)),
            ]
        )
        return GitHubEvidence(
            repo=repo,
            info=self.info,
            releases=self.releases,
            pull_requests=self.prs,
            clock=FakeClock(NOW),
            bots=bots,
            tag_policy=StableTagPolicy(),
            release_count=6,
            eligibility=eligibility,
            thresholds=_THRESHOLDS,
        )

    def drawn(self) -> list[RepositoryRecord]:
        return [record for writer in self.writers.values() for record in writer.read_all()]

    def status(self, stage: str, unit: str) -> ProgressStatus | None:
        return self.progress.status_of(stage, unit)

    def _stage(self) -> SelectRepositories:
        evaluate = EvaluateCandidates(
            search=self.search,
            evidence_factory=self.evidence,
            criteria_for=lambda language: selection_criteria(_THRESHOLDS, language),
            writer=self.candidates,
            progress=self.progress,
            logger=self.logger,
            min_stars=_THRESHOLDS.min_stars,
            search_limit=1000,
        )
        draw = DrawRepositories(
            reader=self.candidates,
            writers=self.writers,
            sampler=SeededSampler(2026),
            progress=self.progress,
            logger=self.logger,
            starters=20,
            reserves=4,
        )
        return SelectRepositories(evaluate, draw, self.progress, self.logger)


def _messages(world: _World, prefix: str) -> list[str]:
    return [message for message in world.logger.infos if message.startswith(prefix)]


def test_happy_path_evaluates_every_candidate_then_draws() -> None:
    world = _World()

    summary = world.stage.run(StageOptions())

    assert len(summary.completed) == _TOTAL + 1
    assert DrawRepositories.UNIT in summary.completed
    assert not summary.has_failures
    assert len(world.candidates.read_all()) == _TOTAL
    assert {
        member: len(writer.read_all()) for member, writer in world.writers.items()
    } == _DRAWN_BY_MEMBER
    drawn = world.drawn()
    assert sum(record.status is RepositoryStatus.STARTER for record in drawn) == 40
    assert sum(record.status is RepositoryStatus.RESERVE for record in drawn) == 8
    assert len(_messages(world, "draw ")) == len(Language)
    assert world.status(*_DRAW_UNIT) is ProgressStatus.OK


def test_a_pending_failure_postpones_the_draw() -> None:
    world = _World()
    world.info.down = {_repo(Language.TYPESCRIPT, 3)}

    summary = world.stage.run(StageOptions())

    assert summary.failed == ("typescript:typescript__repo-03",)
    assert world.drawn() == []
    assert world.status(*_DRAW_UNIT) is None
    assert world.logger.infos == ["draw postponed: 1 candidates failed"]


def test_the_draw_runs_once_the_failed_candidate_is_evaluated() -> None:
    world = _World()
    world.info.down = {_repo(Language.TYPESCRIPT, 3)}
    world.stage.run(StageOptions())
    world.info.down = set()

    second = world.stage.run(StageOptions())

    assert second.completed == ("typescript:typescript__repo-03", DrawRepositories.UNIT)
    assert len(second.skipped) == _TOTAL - 1
    assert {member: len(w.read_all()) for member, w in world.writers.items()} == _DRAWN_BY_MEMBER


def test_only_never_draws_even_when_everything_is_evaluated() -> None:
    world = _World()

    summary = world.stage.run(StageOptions(only=frozenset({_repo(Language.TYPESCRIPT, 0)})))

    assert len(summary.completed) == 1
    assert world.drawn() == []
    assert world.status(*_DRAW_UNIT) is None
    assert world.logger.infos == ["draw skipped (--only)"]


def test_an_earlier_failure_followed_by_only_does_not_draw_with_a_partial_pool() -> None:
    world = _World()
    broken = _repo(Language.TYPESCRIPT, 3)
    world.info.down = {broken}
    world.stage.run(StageOptions())
    world.info.down = set()

    summary = world.stage.run(StageOptions(only=frozenset({_repo(Language.PYTHON, 0)})))

    assert not summary.has_failures
    assert world.status(EvaluateCandidates.STAGE, f"typescript:{broken}") is ProgressStatus.FAILURE
    assert world.drawn() == []
    assert world.status(*_DRAW_UNIT) is None
    assert world.logger.infos[-1] == "draw skipped (--only)"


def test_the_draw_is_gated_by_the_progress_of_the_whole_search_not_by_this_run() -> None:
    world = _World()
    world.stage.run(StageOptions(only=frozenset({_repo(Language.TYPESCRIPT, 0)})))
    world.logger.infos.clear()

    summary = world.stage.run(StageOptions())

    assert len(summary.completed) == _TOTAL
    assert len(world.drawn()) == 48


class _FailingWriter(InMemoryRecords[RepositoryRecord]):
    def overwrite(self, records: Iterable[RepositoryRecord]) -> None:
        raise PermanentError("disk full")


def test_a_failed_draw_unit_is_reported_in_the_summary() -> None:
    world = _World()
    world.writers[Member.P3] = _FailingWriter()

    summary = world.stage.run(StageOptions())

    assert summary.failed == (DrawRepositories.UNIT,)
    assert summary.has_failures
    assert len(summary.completed) == _TOTAL


def test_a_completed_draw_is_not_redone_unless_forced() -> None:
    world = _World()
    world.stage.run(StageOptions())
    first = world.drawn()
    world.writers[Member.P3].overwrite([])
    world.logger.infos.clear()

    world.stage.run(StageOptions())

    assert world.writers[Member.P3].read_all() == []
    assert _messages(world, "draw ") == []

    world.stage.run(StageOptions(force=True))

    assert sorted(world.drawn(), key=str) == sorted(first, key=str)


def test_force_with_only_does_not_redraw() -> None:
    world = _World()
    world.stage.run(StageOptions())
    world.writers[Member.P3].overwrite([])

    world.stage.run(StageOptions(force=True, only=frozenset({_repo(Language.TYPESCRIPT, 0)})))

    assert world.writers[Member.P3].read_all() == []


def test_candidates_from_older_searches_are_not_drawn() -> None:
    world = _World()
    old = [
        CandidateRecord(RepoId("old", f"repo-{n}"), language, True, None, 6, 900, 0.9, 0.1)
        for language in Language
        for n in range(30)
    ]
    world.candidates.overwrite(old)

    world.stage.run(StageOptions())

    current = {_repo(language, n) for language in Language for n in range(_PER_LANGUAGE)}
    assert {record.repo_id for record in world.drawn()} <= current
    assert len(world.drawn()) == 48
