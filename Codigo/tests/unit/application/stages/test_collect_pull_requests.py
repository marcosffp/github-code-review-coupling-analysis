from collections import Counter
from dataclasses import replace

from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.application.release_lookup import ReleaseLookup
from revarq.application.roster import RepositoryRoster
from revarq.application.stage_options import StageOptions
from revarq.application.stages.collect_pull_requests import CollectPullRequests
from revarq.application.unit_of_work import RunSummary
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.models.sha import Sha
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.pull_request_type_classifier import PullRequestTypeClassifier
from revarq.domain.rules.pull_request_type_table import DEFAULT_PR_TYPE_TABLE
from revarq.domain.rules.release_selector import ReleaseSelector
from revarq.domain.rules.stable_tag_policy import StableTagPolicy
from revarq.domain.sampling.delta_sample import select_delta_sample
from revarq.domain.sampling.seeded_sampler import SeededSampler
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.scenario import MODULES, Scenario

_STAGE = "collect-pull-requests"
_UNIT = "acme__widgets"
_REPO = RepoId("acme", "widgets")


class _Harness:
    def __init__(
        self,
        scenario: Scenario | None = None,
        status: RepositoryStatus = RepositoryStatus.STARTER,
        module_count: int | None = 3,
        releases: list[ReleaseRecord] | None = None,
    ) -> None:
        self.scenario = scenario or Scenario()
        repo = self.scenario.repo_id
        selector = ReleaseSelector(StableTagPolicy(), 6)
        self.release_records = releases or list(selector.select(repo, self.scenario.tags))
        self.records: InMemoryRecords[PullRequestRecord] = InMemoryRecords()
        self.progress_records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
        self.progress = RecordProgressStore(
            self.progress_records, self.progress_records, FakeClock()
        )
        self.logger = FakeRunLogger()
        roster = RepositoryRoster(
            [RepositoryRecord(repo, Member.P2, Language.PYTHON, status, module_count=module_count)]
        )
        self.stage = CollectPullRequests(
            roster=roster,
            releases=ReleaseLookup(self.release_records),
            pr_source=self.scenario.pr_source,
            info=self.scenario.info,
            checkout=self.scenario.checkout,
            detector=self.scenario.detector,
            bots=BotDetector(),
            type_classifier=PullRequestTypeClassifier(DEFAULT_PR_TYPE_TABLE),
            sampler=SeededSampler(42),
            prs_per_repo=20,
            delta_sample_size=3,
            records=self.records,
            progress=self.progress,
            logger=self.logger,
        )

    def run(self, options: StageOptions | None = None) -> RunSummary:
        return self.stage.run(options or StageOptions())


def test_the_stage_name_is_a_public_class_constant_used_for_the_checkpoint() -> None:
    harness = _Harness()
    harness.run()

    assert CollectPullRequests.STAGE == _STAGE
    assert harness.progress.status_of(CollectPullRequests.STAGE, _UNIT) is ProgressStatus.OK


def test_writes_prs_per_repo_records_with_equal_quota_per_window() -> None:
    harness = _Harness()

    summary = harness.run()

    records = harness.records.read_all()
    assert summary == RunSummary(completed=(_UNIT,), skipped=(), failed=())
    assert len(records) == 20
    assert Counter(record.window.number for record in records) == {1: 4, 2: 4, 3: 4, 4: 4, 5: 4}
    assert harness.logger.infos == []


def test_marks_exactly_the_delta_sample_size_records() -> None:
    harness = _Harness()

    harness.run()

    flagged = [record for record in harness.records.read_all() if record.in_delta_sample]
    assert len(flagged) == 3
    assert all(record.touched_module_count >= 1 for record in flagged)


def test_records_carry_the_member_and_the_release_layout() -> None:
    harness = _Harness()

    harness.run()

    for record in harness.records.read_all():
        assert record.member is Member.P2
        assert record.total_modules == len(MODULES)
        assert set(record.touched_modules) <= set(MODULES)
        assert record.touched_module_count == 1


def test_each_pull_request_falls_in_the_window_of_its_merge_date() -> None:
    harness = _Harness()
    harness.run()
    releases = harness.release_records

    for record in harness.records.read_all():
        window = record.window.number
        assert releases[window - 1].release_date < record.merged_at <= releases[window].release_date


def test_only_eligible_pull_requests_are_written() -> None:
    harness = _Harness()
    harness.run()
    eligible = {
        pr.number
        for pr in harness.scenario.pull_requests
        if pr.author is not None and not pr.author.is_bot_type
    }

    written = {record.pr_id for record in harness.records.read_all()}

    assert written <= eligible
    assert all(
        any(file.path.startswith("widgets/") for file in pr.files)
        for pr in harness.scenario.pull_requests
        if pr.number in written
    )


def test_takes_one_snapshot_per_closing_release() -> None:
    harness = _Harness()

    harness.run()

    shas = [sha for _, sha in harness.scenario.checkout.calls]
    assert len(shas) == len(set(shas)) == 5
    closing = {release.commit_sha for release in harness.release_records[1:]}
    assert set(shas) == closing


def test_fewer_eligible_pull_requests_writes_them_all_and_logs_it() -> None:
    harness = _Harness(Scenario(window_counts=(2, 2, 2, 2, 2)))

    summary = harness.run()

    assert len(harness.records.read_all()) == 10
    assert summary.completed == (_UNIT,)
    assert harness.logger.infos == [f"{_UNIT}: only 10 eligible pull requests (expected 20)"]


def test_no_eligible_pull_requests_writes_nothing_and_logs_it() -> None:
    harness = _Harness(Scenario(window_counts=(0, 0, 0, 0, 0)))

    summary = harness.run()

    assert harness.records.read_all() == []
    assert summary.completed == (_UNIT,)
    assert harness.logger.infos == [f"{_UNIT}: only 0 eligible pull requests (expected 20)"]


def test_nothing_is_logged_as_short_when_the_unit_fails() -> None:
    scenario = Scenario(window_counts=(2, 2, 2, 2, 2))
    base = _Harness(scenario)
    stale = replace(base.release_records[-1], commit_sha=Sha("e" * 40))
    failing = _Harness(scenario, releases=[*base.release_records[:-1], stale])

    summary = failing.run()

    assert summary.failed == (_UNIT,)
    assert failing.logger.infos == []


def test_the_delta_sample_uses_the_delta_label_derived_per_repository() -> None:
    harness = _Harness()
    harness.run()
    records = harness.records.read_all()
    unflagged = [replace(record, in_delta_sample=False) for record in records]

    expected = select_delta_sample(unflagged, 3, SeededSampler(42).derive("delta:acme__widgets"))

    assert {record.pr_id for record in records if record.in_delta_sample} == expected


def test_rerunning_with_force_replaces_the_records_with_the_same_content() -> None:
    harness = _Harness()
    harness.run()
    first = harness.records.read_all()

    summary = harness.run(StageOptions(force=True))

    assert summary.completed == (_UNIT,)
    assert harness.records.read_all() == first


def test_a_completed_unit_is_skipped_without_force() -> None:
    harness = _Harness()
    harness.run()
    calls = harness.scenario.pr_source.calls

    summary = harness.run()

    assert summary.skipped == (_UNIT,)
    assert harness.scenario.pr_source.calls == calls


def test_reserves_and_unselected_repositories_are_not_processed() -> None:
    reserve = _Harness(status=RepositoryStatus.RESERVE)
    other = _Harness()

    assert reserve.run() == RunSummary((), (), ())
    assert other.run(StageOptions(only=frozenset({RepoId("x", "y")}))) == RunSummary((), (), ())
    assert reserve.records.read_all() == []


def test_a_repository_without_releases_fails_only_its_unit() -> None:
    harness = _Harness(releases=[_shifted_release(Scenario())])

    summary = harness.run()

    assert summary.failed == (_UNIT,)
    assert harness.records.read_all() == []
    assert harness.progress.status_of(_STAGE, _UNIT) is ProgressStatus.FAILURE
    assert _UNIT in harness.logger.failures[0][1]


def test_a_repository_data_error_becomes_a_failure_of_that_unit() -> None:
    harness = _Harness()
    releases = [*harness.release_records, harness.release_records[1]]
    broken = _Harness(harness.scenario, releases=releases)

    summary = broken.run()

    assert summary.failed == (_UNIT,)
    assert broken.logger.failures == [(_UNIT, f"{_UNIT}: repository {_REPO} repeats release R1")]


def test_a_snapshot_failure_does_not_write_partial_records() -> None:
    scenario = Scenario()
    harness = _Harness(scenario)
    stale = replace(harness.release_records[-1], commit_sha=Sha("e" * 40))
    releases = [*harness.release_records[:-1], stale]
    failing = _Harness(scenario, releases=releases)

    summary = failing.run()

    assert summary.failed == (_UNIT,)
    assert failing.records.read_all() == []


def test_the_draw_is_deterministic_across_runs() -> None:
    first, second = _Harness(), _Harness()
    first.run()
    second.run()

    assert first.records.read_all() == second.records.read_all()


def _shifted_release(scenario: Scenario) -> ReleaseRecord:
    selector = ReleaseSelector(StableTagPolicy(), 6)
    first = selector.select(scenario.repo_id, scenario.tags)[0]
    return replace(first, repo_id=RepoId("other", "repo"))


def test_an_unchecked_starter_is_skipped_and_logged() -> None:
    unchecked = _Harness(module_count=None)
    checked = _Harness()

    assert unchecked.run() == RunSummary((), (), ())
    assert unchecked.records.read_all() == []
    assert unchecked.logger.infos == [f"{_UNIT}: skipped, not checked yet (run revarq-check-repo)"]
    assert checked.run().completed == (_UNIT,)
