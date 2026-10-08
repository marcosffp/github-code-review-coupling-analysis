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
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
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
            ai_agents=AiAgentDetector(),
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


def test_writes_every_merged_pull_request_of_the_windows_without_a_quota() -> None:
    harness = _Harness()

    summary = harness.run()

    records = harness.records.read_all()
    in_windows = [
        pr
        for pr in harness.scenario.pull_requests
        if pr.merged_at is not None
        and harness.release_records[0].release_date
        < pr.merged_at
        <= harness.release_records[-1].release_date
    ]
    assert summary == RunSummary(completed=(_UNIT,), skipped=(), failed=())
    assert {record.pr_id for record in records} == {pr.number for pr in in_windows}
    # 6 elegíveis por janela, mais 4 de bot e 1 só de testes (todos na W1 a W4)
    assert Counter(record.window.number for record in records) == {1: 8, 2: 7, 3: 7, 4: 7, 5: 6}
    assert harness.logger.infos == []


def test_bot_pull_requests_are_collected_and_flagged() -> None:
    harness = _Harness()

    harness.run()

    bots = [record for record in harness.records.read_all() if record.author_is_bot]
    assert len(bots) == 4
    assert {record.author_login for record in bots} == {"dependabot[bot]"}
    assert not any(record.author_is_ai_agent for record in bots)


def test_pull_requests_without_human_review_are_collected_and_flagged() -> None:
    harness = _Harness(Scenario(unreviewed_prs=3))

    harness.run()

    records = harness.records.read_all()
    unreviewed = [record for record in records if not record.had_human_review]
    assert len(unreviewed) == 3
    assert all(record.reviewer_count == 0 for record in unreviewed)
    assert all(record.reviewer_count >= 1 for record in records if record.had_human_review)


def test_a_pull_request_without_production_files_is_collected_with_zero() -> None:
    harness = _Harness()

    harness.run()

    only_tests = [record for record in harness.records.read_all() if record.production_files == 0]
    assert len(only_tests) == 1
    assert only_tests[0].changed_files == 1
    assert only_tests[0].touched_module_count == 0


def test_marks_exactly_the_delta_sample_size_records() -> None:
    harness = _Harness()

    harness.run()

    flagged = [record for record in harness.records.read_all() if record.in_delta_sample]
    assert len(flagged) == 3
    assert all(record.touched_module_count >= 1 for record in flagged)


def test_the_delta_sample_only_takes_pull_requests_the_old_eligibility_accepts() -> None:
    harness = _Harness(Scenario(unreviewed_prs=10))

    harness.run()

    flagged = [record for record in harness.records.read_all() if record.in_delta_sample]
    assert len(flagged) == 3
    assert all(not record.author_is_bot for record in flagged)
    assert all(record.had_human_review for record in flagged)
    assert all(record.production_files >= 1 for record in flagged)


def test_records_carry_the_member_and_the_release_layout() -> None:
    harness = _Harness()

    harness.run()

    for record in harness.records.read_all():
        assert record.member is Member.P2
        assert record.total_modules == len(MODULES)
        assert set(record.touched_modules) <= set(MODULES)
        assert record.touched_module_count == (1 if record.production_files else 0)


def test_each_pull_request_falls_in_the_window_of_its_merge_date() -> None:
    harness = _Harness()
    harness.run()
    releases = harness.release_records

    for record in harness.records.read_all():
        window = record.window.number
        assert releases[window - 1].release_date < record.merged_at <= releases[window].release_date


def test_takes_one_snapshot_per_closing_release() -> None:
    harness = _Harness()

    harness.run()

    shas = [sha for _, sha in harness.scenario.checkout.calls]
    assert len(shas) == len(set(shas)) == 5
    closing = {release.commit_sha for release in harness.release_records[1:]}
    assert set(shas) == closing


def test_a_short_delta_sample_still_writes_every_pull_request_and_logs_it() -> None:
    harness = _Harness(Scenario(window_counts=(1, 0, 0, 0, 0)))

    summary = harness.run()

    records = harness.records.read_all()
    assert summary.completed == (_UNIT,)
    assert len(records) == 1 + 4 + 1  # 1 elegível, 4 de bot e 1 só de testes
    assert sum(record.in_delta_sample for record in records) == 1
    assert harness.logger.infos == [
        f"{_UNIT}: only 1 eligible pull requests for the delta sample (expected 3; 1 eligible of 6)"
    ]


def test_without_eligible_pull_requests_everything_is_still_written() -> None:
    harness = _Harness(Scenario(window_counts=(0, 0, 0, 0, 0)))

    summary = harness.run()

    records = harness.records.read_all()
    assert summary.completed == (_UNIT,)
    assert len(records) == 5
    assert not any(record.in_delta_sample for record in records)
    assert len(harness.logger.infos) == 1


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
    unflagged = [
        replace(record, in_delta_sample=False)
        for record in records
        if not record.author_is_bot and record.had_human_review and record.production_files >= 1
    ]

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
