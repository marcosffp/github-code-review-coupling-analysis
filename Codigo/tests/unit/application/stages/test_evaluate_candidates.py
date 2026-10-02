from collections.abc import Callable, Mapping, Sequence
from datetime import datetime

import pytest

from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.application.selection.github_evidence import GitHubEvidence
from revarq.application.selection.selection_criteria import selection_criteria
from revarq.application.stage_options import StageOptions
from revarq.application.stages.select_repositories import EvaluateCandidates
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.criterion import RepositoryCriterion
from revarq.domain.criteria.repository_evidence import RepositoryEvidence
from revarq.domain.eligibility.author_is_human import AuthorIsHuman
from revarq.domain.eligibility.has_human_reviewer import HasHumanReviewer
from revarq.domain.eligibility.merged_into_branch import MergedIntoBranch
from revarq.domain.eligibility.pull_request_eligibility import PullRequestEligibility
from revarq.domain.eligibility.touches_production_code import TouchesProductionCode
from revarq.domain.errors import ContractViolation, PermanentError, TransientError
from revarq.domain.models.candidate_record import DATA_ERROR, UNAVAILABLE, CandidateRecord
from revarq.domain.models.language import Language
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.domain.models.window_index import WindowIndex
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.production_files import production_files_for
from revarq.domain.rules.stable_tag_policy import StableTagPolicy
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_github import FakeRepositoryInfo
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.scenario import NOW, Scenario

_THRESHOLDS = AcceptanceThresholds()
_UNIT = "python:acme__widgets"


class _RecordingSearch:
    def __init__(self, inner: Scenario) -> None:
        self._inner = inner
        self.requests: list[tuple[Language, int, int]] = []

    def search(self, language: Language, min_stars: int, limit: int) -> tuple[RepoId, ...]:
        self.requests.append((language, min_stars, limit))
        return self._inner.search.search(language, min_stars, limit)


class _FailingEvidence:
    """Evidência cuja primeira consulta levanta o erro dado."""

    def __init__(self, error: Exception) -> None:
        self._error = error

    def metadata(self) -> RepositoryMetadata:
        raise self._error

    def now(self) -> datetime:
        raise self._error

    def stable_release_count(self) -> int:
        raise self._error

    def merged_prs_last_24_months(self) -> int:
        raise self._error

    def distinct_human_reviewers(self) -> int:
        raise self._error

    def reviewed_ratio(self) -> float:
        raise self._error

    def bot_ratio(self) -> float:
        raise self._error

    def eligible_prs_per_window(self) -> Mapping[WindowIndex, int]:
        raise self._error

    def merged_at_ratio(self) -> float:
        raise self._error

    def module_count(self) -> int:
        raise self._error

    def extractor_succeeds(self) -> bool:
        raise self._error


def _failing(error: Exception) -> Callable[[RepoId, Language], RepositoryEvidence]:
    return lambda repo, language: _FailingEvidence(error)


class _Harness:
    def __init__(
        self,
        scenario: Scenario,
        evidence_factory: Callable[[RepoId, Language], RepositoryEvidence] | None = None,
    ) -> None:
        self.scenario = scenario
        self.search = _RecordingSearch(scenario)
        self.candidates: InMemoryRecords[CandidateRecord] = InMemoryRecords()
        progress_records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
        self.progress = RecordProgressStore(progress_records, progress_records, FakeClock())
        self.logger = FakeRunLogger()
        self.stage = EvaluateCandidates(
            search=self.search,
            evidence_factory=evidence_factory or self._github_evidence,
            criteria_for=self._criteria,
            writer=self.candidates,
            progress=self.progress,
            logger=self.logger,
            min_stars=_THRESHOLDS.min_stars,
            search_limit=777,
        )

    def _criteria(self, language: Language) -> Sequence[RepositoryCriterion]:
        return selection_criteria(_THRESHOLDS, language)

    def _github_evidence(self, repo: RepoId, language: Language) -> RepositoryEvidence:
        bots = BotDetector()
        eligibility = PullRequestEligibility(
            [
                MergedIntoBranch(self.scenario.branch),
                AuthorIsHuman(bots),
                HasHumanReviewer(bots),
                TouchesProductionCode(production_files_for(language)),
            ]
        )
        return GitHubEvidence(
            repo=repo,
            info=self.scenario.info,
            releases=self.scenario.releases,
            pull_requests=self.scenario.pr_source,
            clock=FakeClock(NOW),
            bots=bots,
            tag_policy=StableTagPolicy(),
            release_count=6,
            eligibility=eligibility,
            thresholds=_THRESHOLDS,
        )


def test_stage_name_is_public() -> None:
    assert EvaluateCandidates.STAGE == "select-repositories"


def test_approved_candidate_is_recorded_with_its_metrics() -> None:
    harness = _Harness(Scenario())

    summary = harness.stage.run(StageOptions())

    assert summary.completed == (_UNIT,)
    [record] = harness.candidates.read_all()
    assert record.accepted
    assert record.failed_criterion is None
    assert record.language is Language.PYTHON
    assert record.stable_release_count == 6
    assert record.merged_pr_total == 2000
    assert record.reviewed_pr_ratio is not None
    assert record.bot_pr_ratio is not None
    assert harness.progress.status_of("select-repositories", _UNIT) is ProgressStatus.OK


def test_rejected_at_c3_records_c3_without_fetching_pull_requests() -> None:
    scenario = Scenario(stars=10)
    harness = _Harness(scenario)

    harness.stage.run(StageOptions())

    [record] = harness.candidates.read_all()
    assert (record.accepted, record.failed_criterion) == (False, "C3")
    assert (record.stable_release_count, record.reviewed_pr_ratio, record.bot_pr_ratio) == (
        None,
        None,
        None,
    )
    assert scenario.pr_source.calls == 0
    assert scenario.releases.calls == 0


def test_rejected_at_c7_keeps_the_ratios_computed_before_it() -> None:
    harness = _Harness(Scenario(unreviewed_prs=40))

    harness.stage.run(StageOptions())

    [record] = harness.candidates.read_all()
    assert record.failed_criterion == "C7"
    assert record.stable_release_count == 6
    assert record.reviewed_pr_ratio is not None
    assert record.bot_pr_ratio is None


def test_only_the_first_failed_criterion_is_recorded() -> None:
    harness = _Harness(Scenario(stars=10, has_build_manifest=True, bot_prs=40))

    harness.stage.run(StageOptions())

    assert [record.failed_criterion for record in harness.candidates.read_all()] == ["C3"]


def test_resume_skips_candidates_already_evaluated() -> None:
    scenario = Scenario()
    harness = _Harness(scenario)
    harness.stage.run(StageOptions())
    calls = scenario.info.calls

    summary = harness.stage.run(StageOptions())

    assert summary.skipped == (_UNIT,)
    assert summary.completed == ()
    assert scenario.info.calls == calls
    assert len(harness.candidates.read_all()) == 1


def test_force_evaluates_again_and_replaces_the_record() -> None:
    scenario = Scenario()
    harness = _Harness(scenario)
    harness.stage.run(StageOptions())
    calls = scenario.info.calls

    summary = harness.stage.run(StageOptions(force=True))

    assert summary.completed == (_UNIT,)
    assert scenario.info.calls == 2 * calls
    assert len(harness.candidates.read_all()) == 1


def test_only_filters_the_repositories_to_evaluate() -> None:
    scenario = Scenario()
    harness = _Harness(scenario)
    other = RepoId("acme", "other")

    summary = harness.stage.run(StageOptions(only=frozenset({other})))

    assert summary.completed == ()
    assert scenario.info.calls == 0
    assert harness.candidates.read_all() == []


def test_searches_every_language_passing_min_stars_and_limit() -> None:
    harness = _Harness(Scenario())

    harness.stage.run(StageOptions())

    assert harness.search.requests == [
        (language, _THRESHOLDS.min_stars, 777) for language in Language
    ]


def test_search_units_cover_all_languages_ignoring_only() -> None:
    harness = _Harness(Scenario())

    units = harness.stage.search_units()

    assert units == {_UNIT: (Language.PYTHON, RepoId("acme", "widgets"))}


def test_unavailable_repository_is_a_terminal_rejection() -> None:
    scenario = Scenario()
    scenario.info = FakeRepositoryInfo({}, {})  # a fonte levanta RepositoryUnavailable
    harness = _Harness(scenario)

    summary = harness.stage.run(StageOptions())

    assert summary.completed == (_UNIT,)
    [record] = harness.candidates.read_all()
    assert (record.accepted, record.failed_criterion) == (False, UNAVAILABLE)
    assert (record.stable_release_count, record.merged_pr_total) == (None, None)
    assert harness.progress.status_of("select-repositories", _UNIT) is ProgressStatus.OK
    assert harness.logger.failures == []


def test_bad_repository_data_is_a_terminal_rejection_with_the_message_logged() -> None:
    error = ContractViolation("malformed repository data")
    harness = _Harness(Scenario(), _failing(error))

    summary = harness.stage.run(StageOptions())

    assert summary.completed == (_UNIT,)
    [record] = harness.candidates.read_all()
    assert (record.accepted, record.failed_criterion) == (False, DATA_ERROR)
    [(unit, reason)] = harness.logger.failures
    assert unit == _UNIT
    assert "malformed repository data" in reason
    assert harness.progress.status_of("select-repositories", _UNIT) is ProgressStatus.OK


@pytest.mark.parametrize("error", [TransientError("HTTP 502"), PermanentError("HTTP 404")])
def test_other_errors_fail_the_unit_and_write_nothing(error: Exception) -> None:
    harness = _Harness(Scenario(), _failing(error))

    summary = harness.stage.run(StageOptions())

    assert summary.failed == (_UNIT,)
    assert harness.candidates.read_all() == []
    assert harness.progress.status_of("select-repositories", _UNIT) is ProgressStatus.FAILURE


@pytest.mark.parametrize("force", [False, True])
def test_failed_unit_is_retried_on_the_next_run(force: bool) -> None:
    harness = _Harness(Scenario(), _failing(TransientError("HTTP 502")))
    harness.stage.run(StageOptions())

    summary = harness.stage.run(StageOptions(force=force))

    assert summary.failed == (_UNIT,)
