"""A coleta de PRs grava o controle de qualidade de cada repositório (protocolo 7.12)."""

from collections.abc import Collection
from dataclasses import replace
from datetime import date, datetime

from revarq.adapters.github.graphql.in_memory_search_tally import InMemorySearchTally
from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.application.release_lookup import ReleaseLookup
from revarq.application.roster import RepositoryRoster
from revarq.application.stage_options import StageOptions
from revarq.application.stages.collect_pull_requests import CollectPullRequests
from revarq.domain.models.collection_qc_record import CollectionQcRecord
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from revarq.domain.rules.pull_request_type_classifier import PullRequestTypeClassifier
from revarq.domain.rules.pull_request_type_table import DEFAULT_PR_TYPE_TABLE
from revarq.domain.rules.release_selector import ReleaseSelector
from revarq.domain.rules.stable_tag_policy import StableTagPolicy
from revarq.domain.sampling.seeded_sampler import SeededSampler
from revarq.ports.pull_request_source import PullRequestSource
from revarq.ports.search_tally import SearchTally
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_github import FakePullRequestSource
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_collection_qc_store import InMemoryCollectionQcStore
from tests.fakes.in_memory_pull_request_store import InMemoryPullRequestStore
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.scenario import Scenario

_REPO = RepoId("acme", "widgets")


class _CappedSource:
    """Faz a busca parecer ter chegado ao teto, depois de delegar à fonte de verdade."""

    def __init__(self, inner: PullRequestSource, tally: SearchTally) -> None:
        self._inner = inner
        self._tally = tally

    def merged_between(
        self,
        repo: RepoId,
        base_branch: str,
        start: datetime,
        end: datetime,
        *,
        known: Collection[int] = (),
    ) -> tuple[PullRequest, ...]:
        found = self._inner.merged_between(repo, base_branch, start, end, known=known)
        self._tally.record_search(repo, 1000, at_cap=True)
        return found


class _HidingSource:
    """Devolve um PR a menos do que a busca contou, como uma coleta que perdeu um PR."""

    def __init__(self, inner: PullRequestSource) -> None:
        self._inner = inner

    def merged_between(
        self,
        repo: RepoId,
        base_branch: str,
        start: datetime,
        end: datetime,
        *,
        known: Collection[int] = (),
    ) -> tuple[PullRequest, ...]:
        return self._inner.merged_between(repo, base_branch, start, end, known=known)[:-1]


class _Harness:
    def __init__(  # noqa: PLR0913 - uma variação do cenário por parâmetro
        self,
        scenario: Scenario | None = None,
        *,
        with_tally: bool = True,
        store: InMemoryPullRequestStore | None = None,
        capped: bool = False,
        hiding: bool = False,
        grid: FixedWindowGrid | None = None,
    ) -> None:
        self.scenario = scenario or Scenario()
        self.tally = InMemorySearchTally()
        self.store = store or InMemoryPullRequestStore()
        self.qc = InMemoryCollectionQcStore()
        records = list(ReleaseSelector(StableTagPolicy(), 6).select(_REPO, self.scenario.tags))
        source: PullRequestSource = FakePullRequestSource(
            {_REPO: self.scenario.pull_requests}, self.tally if with_tally else None
        )
        if capped:
            source = _CappedSource(source, self.tally)
        if hiding:
            source = _HidingSource(source)
        progress_rows: InMemoryRecords[ProgressRecord] = InMemoryRecords()
        roster = RepositoryRoster(
            [
                RepositoryRecord(
                    _REPO, Member.P2, Language.PYTHON, RepositoryStatus.STARTER, module_count=3
                )
            ]
        )
        self.stage = CollectPullRequests(
            roster=roster,
            releases=ReleaseLookup(records),
            pr_source=source,
            info=self.scenario.info,
            checkout=self.scenario.checkout,
            detector=self.scenario.detector,
            bots=BotDetector(),
            type_classifier=PullRequestTypeClassifier(DEFAULT_PR_TYPE_TABLE),
            sampler=SeededSampler(42),
            ai_agents=AiAgentDetector(),
            delta_sample_size=3,
            store=self.store,
            progress=RecordProgressStore(progress_rows, progress_rows, FakeClock()),
            logger=FakeRunLogger(),
            search_tally=self.tally if with_tally else None,
            qc_store=self.qc,
            grid=grid,
        )

    def run(self) -> None:
        self.stage.run(StageOptions())

    def row(self) -> CollectionQcRecord:
        (row,) = self.qc.read_all()
        return row


def test_the_row_compares_the_storage_with_the_sum_of_the_searches() -> None:
    harness = _Harness()

    harness.run()

    row = harness.row()
    stored = len(harness.store.records_of(_REPO))
    assert stored > 0
    assert row == CollectionQcRecord(_REPO, stored, stored, 0, 0, 0, 0)
    assert row.ok


def test_a_resumed_run_reports_the_same_sum_as_the_first_run() -> None:
    first = _Harness()
    first.run()
    resumed = _Harness(store=first.store)

    resumed.run()

    assert resumed.row() == first.row()
    assert resumed.row().search_sum == len(first.store.records_of(_REPO))


def test_a_run_interrupted_midway_is_completed_by_the_resume_with_a_matching_row() -> None:
    interrupted_store = InMemoryPullRequestStore(fail_on=14)
    broken = _Harness(store=interrupted_store)
    broken.run()
    saved_before = len(interrupted_store.records_of(_REPO))
    assert broken.qc.read_all() == []  # a unidade falhou: nenhum controle foi gravado
    interrupted_store.fail_on = None
    resumed = _Harness(store=interrupted_store)

    resumed.run()

    total = len(interrupted_store.records_of(_REPO))
    assert 0 < saved_before < total
    assert resumed.row().search_sum == total
    assert resumed.row().ok


def test_a_pull_request_the_searches_found_but_the_collection_dropped_makes_the_row_not_ok() -> (
    None
):
    harness = _Harness(hiding=True)

    harness.run()

    row = harness.row()
    assert row.search_sum == row.stored_prs + 1
    assert not row.ok


def test_without_a_tally_the_sum_is_unknown_and_the_row_is_not_ok() -> None:
    harness = _Harness(with_tally=False)

    harness.run()

    assert harness.row().search_sum is None
    assert not harness.row().ok


def test_truncated_pull_requests_are_counted_and_make_the_row_not_ok() -> None:
    scenario = Scenario()
    scenario.pull_requests[:] = [replace(pr, truncated=True) for pr in scenario.pull_requests]
    harness = _Harness(scenario)

    harness.run()

    row = harness.row()
    assert row.truncated_prs == row.stored_prs > 0
    assert not row.ok


def test_a_search_at_the_cap_is_counted_and_makes_the_row_not_ok() -> None:
    harness = _Harness(capped=True)

    harness.run()

    row = harness.row()
    assert row.searches_at_cap == 1
    assert not row.ok


def test_a_grid_that_touches_the_releases_is_one_search_and_the_row_still_matches() -> None:
    grid = FixedWindowGrid(date(2023, 12, 31), 30, 6)  # (2023-07-05, 2024-01-01] cruza R5
    harness = _Harness(grid=grid)

    harness.run()

    row = harness.row()
    assert row.ok
    assert row.stored_prs == len(harness.store.records_of(_REPO))
    assert harness.store.records_of(_REPO)


def test_a_separate_grid_is_searched_apart_and_the_row_sums_both_searches() -> None:
    grid = FixedWindowGrid(date(2023, 12, 31), 60, 1)  # (2023-11-02, 2024-01-01], depois de R5
    plain = _Harness()
    plain.run()
    harness = _Harness(grid=grid)

    harness.run()

    stored = harness.store.records_of(_REPO)
    only_grid = [record for record in stored if record.window is None]
    assert len(only_grid) == 2  # os PRs de R5 + 10 e + 20 dias
    row = harness.row()
    assert row.ok
    assert row.stored_prs == len(stored) == plain.row().stored_prs + 2
    assert row.search_sum == row.stored_prs


def test_a_resumed_run_with_a_separate_grid_reports_the_same_sum() -> None:
    grid = FixedWindowGrid(date(2023, 12, 31), 60, 1)
    first = _Harness(grid=grid)
    first.run()
    resumed = _Harness(store=first.store, grid=grid)

    resumed.run()

    assert resumed.row() == first.row()
