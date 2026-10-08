from collections import Counter
from collections.abc import Sequence
from dataclasses import replace
from datetime import date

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
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from revarq.domain.rules.pull_request_type_classifier import PullRequestTypeClassifier
from revarq.domain.rules.pull_request_type_table import DEFAULT_PR_TYPE_TABLE
from revarq.domain.rules.release_selector import ReleaseSelector
from revarq.domain.rules.stable_tag_policy import StableTagPolicy
from revarq.domain.sampling.delta_sample import select_delta_sample
from revarq.domain.sampling.seeded_sampler import SeededSampler
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_pull_request_store import InMemoryPullRequestStore
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.scenario import MODULES, Scenario

_STAGE = "collect-pull-requests"
_UNIT = "acme__widgets"
_REPO = RepoId("acme", "widgets")


class _Harness:
    def __init__(  # noqa: PLR0913, PLR0917 - um parâmetro por variação do cenário
        self,
        scenario: Scenario | None = None,
        status: RepositoryStatus = RepositoryStatus.STARTER,
        module_count: int | None = 3,
        releases: list[ReleaseRecord] | None = None,
        fail_on: int | None = None,
        store: InMemoryPullRequestStore | None = None,
        grid: FixedWindowGrid | None = None,
        large_pr_files: int = 100,
    ) -> None:
        self.scenario = scenario or Scenario()
        repo = self.scenario.repo_id
        selector = ReleaseSelector(StableTagPolicy(), 6)
        self.release_records = releases or list(selector.select(repo, self.scenario.tags))
        self.records = store or InMemoryPullRequestStore(fail_on)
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
            store=self.records,
            progress=self.progress,
            logger=self.logger,
            grid=grid,
            large_pr_files=large_pr_files,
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
    assert Counter(record.window.number for record in records if record.window) == {
        1: 8,
        2: 7,
        3: 7,
        4: 7,
        5: 6,
    }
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
        assert record.window is not None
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


def test_a_snapshot_failure_keeps_the_pull_requests_already_saved_and_fails_the_unit() -> None:
    scenario = Scenario()
    harness = _Harness(scenario)
    stale = replace(harness.release_records[-1], commit_sha=Sha("e" * 40))
    releases = [*harness.release_records[:-1], stale]
    failing = _Harness(scenario, releases=releases)

    summary = failing.run()

    assert summary.failed == (_UNIT,)
    assert failing.progress.status_of(_STAGE, _UNIT) is ProgressStatus.FAILURE
    saved = failing.records.read_all()
    assert saved  # os PRs das janelas anteriores à que falhou
    assert all(record.window is not None and record.window.number < 5 for record in saved)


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


def test_each_pull_request_is_saved_with_its_children() -> None:
    harness = _Harness()

    harness.run()

    bundles = harness.records.bundles.values()
    assert harness.records.saved_order == sorted(harness.records.saved_order)
    for bundle in bundles:
        assert all(f.pr_id == bundle.pull_request.pr_id for f in bundle.files)
        assert len(bundle.files) == bundle.pull_request.changed_files
    reviewed = [b for b in bundles if b.pull_request.had_human_review]
    assert all(b.reviews and b.inline_comments and b.conversation_comments for b in reviewed)


def test_the_comment_rows_of_every_pull_request_add_up_to_its_comment_count() -> None:
    harness = _Harness()

    harness.run()

    for bundle in harness.records.bundles.values():
        inline = sum(row.counts_as_human_comment for row in bundle.inline_comments)
        conversation = sum(row.counts_as_human_comment for row in bundle.conversation_comments)
        counted = inline + conversation
        assert counted == bundle.pull_request.comment_count


def test_the_details_of_the_protocol_come_from_the_pull_request() -> None:
    harness = _Harness()

    harness.run()

    for record in harness.records.read_all():
        assert record.base_ref == harness.scenario.branch
        assert record.stacked is False
        assert record.title.startswith("change ")
        assert record.first_review_at is not None or not record.had_human_review


def test_a_resumed_run_does_not_fetch_the_pull_requests_already_stored() -> None:
    full = _Harness()
    full.run()
    resumed = _Harness(fail_on=20)
    resumed.run()  # grava os PRs até o 19 e falha no 20
    stored = {r.pr_id for r in resumed.records.read_all()}
    assert 0 < len(stored) < len(full.records.read_all())
    resumed.records.fail_on = None

    summary = resumed.run()

    assert summary.completed == (_UNIT,)
    second_call = resumed.scenario.pr_source.requested[-1]
    assert not stored & set(second_call)
    assert set(second_call) | stored == {r.pr_id for r in full.records.read_all()}
    assert resumed.records.read_all() == full.records.read_all()


def test_a_failure_in_the_middle_leaves_the_earlier_pull_requests_and_not_the_failed_one() -> None:
    harness = _Harness(fail_on=20)

    summary = harness.run()

    assert summary.failed == (_UNIT,)
    stored = {r.pr_id for r in harness.records.read_all()}
    assert stored == set(range(1, 20)) & stored
    assert 20 not in stored
    assert harness.progress.status_of(_STAGE, _UNIT) is ProgressStatus.FAILURE


def test_the_delta_sample_of_a_resumed_run_equals_that_of_an_uninterrupted_one() -> None:
    full = _Harness()
    full.run()
    resumed = _Harness(fail_on=30)
    resumed.run()
    resumed.records.fail_on = None
    resumed.run()

    flagged = {r.pr_id for r in resumed.records.read_all() if r.in_delta_sample}

    assert flagged == {r.pr_id for r in full.records.read_all() if r.in_delta_sample}
    assert len(flagged) == 3


def test_force_collects_everything_again_from_scratch() -> None:
    harness = _Harness()
    harness.run()
    first = harness.records.read_all()
    harness.records.saved_order.clear()

    summary = harness.run(StageOptions(force=True))

    assert summary.completed == (_UNIT,)
    assert sorted(harness.records.saved_order) == [r.pr_id for r in first]
    assert harness.records.read_all() == first


def test_a_second_run_over_stored_pull_requests_fetches_saves_and_rewrites_nothing() -> None:
    first = _Harness()
    first.run()
    first.records.saved_order.clear()
    second = _Harness(store=first.records)
    updates: list[int] = []
    original = first.records.update_records

    def spy(repo: RepoId, records: Sequence[PullRequestRecord]) -> None:
        updates.append(len(records))
        original(repo, records)

    first.records.update_records = spy  # type: ignore[method-assign]

    summary = second.run()

    assert summary.completed == (_UNIT,)
    assert second.scenario.pr_source.requested[-1] == ()
    assert first.records.saved_order == []
    assert updates == []


# --- janelas fixas (Plano 10, tarefa 403) ---------------------------------------------------
# releases do cenário: R0 = 2023-01-01T12Z, de 60 em 60 dias, R5 = 2023-10-28T12Z.
# grade: 6 janelas de 30 dias, (2023-07-05, 2024-01-01]; cruza R3 a R5 e passa de R5.
_GRID = FixedWindowGrid(date(2023, 12, 31), 30, 6)


def _collected_by_window(records: list[PullRequestRecord]) -> dict[str, set[int]]:
    def ids(has_window: bool, has_fixed: bool) -> set[int]:
        return {
            r.pr_id
            for r in records
            if (r.window is not None) is has_window and (r.fixed_window is not None) is has_fixed
        }

    return {
        "both": ids(True, True),
        "release_only": ids(True, False),
        "grid_only": ids(False, True),
    }


def test_without_study_no_fixed_window_is_set_and_one_search_is_made() -> None:
    harness = _Harness()

    harness.run()

    assert all(record.fixed_window is None for record in harness.records.read_all())
    assert all(record.window is not None for record in harness.records.read_all())
    assert harness.scenario.pr_source.calls == 1


def test_with_a_grid_the_collection_covers_the_union_of_both_intervals() -> None:
    harness = _Harness(grid=_GRID)

    summary = harness.run()

    assert not summary.has_failures
    assert harness.scenario.pr_source.calls == 1  # os dois intervalos se cruzam: uma busca só
    records = harness.records.read_all()
    r0, r5 = harness.release_records[0].release_date, harness.release_records[-1].release_date
    grid_start, grid_end = _GRID.span()
    expected = {
        pr.number
        for pr in harness.scenario.pull_requests
        if pr.merged_at is not None
        and (r0 < pr.merged_at <= r5 or grid_start < pr.merged_at <= grid_end)
    }
    assert {record.pr_id for record in records} == expected
    kinds = _collected_by_window(records)
    assert all(kinds.values()), kinds  # o cenário tem PRs de cada tipo


def test_every_pull_request_gets_the_fixed_window_of_its_merge_date() -> None:
    harness = _Harness(grid=_GRID)
    harness.run()

    for record in harness.records.read_all():
        assert record.fixed_window == _GRID.window_of(record.merged_at)


def test_the_release_window_is_untouched_by_the_grid() -> None:
    plain, studied = _Harness(), _Harness(grid=_GRID)
    plain.run()
    studied.run()

    plain_windows = {r.pr_id: r.window for r in plain.records.read_all()}
    studied_windows = {r.pr_id: r.window for r in studied.records.read_all() if r.window}
    assert studied_windows == plain_windows


def test_pull_requests_only_in_the_grid_are_left_out_of_the_delta_sample() -> None:
    harness = _Harness(grid=_GRID)
    harness.run()

    records = harness.records.read_all()
    assert not any(r.in_delta_sample for r in records if r.window is None)
    assert sum(r.in_delta_sample for r in records) == 3


def test_a_pull_request_only_in_the_grid_uses_the_layout_of_the_nearest_release() -> None:
    harness = _Harness(grid=_GRID)
    harness.run()

    only_grid = [r for r in harness.records.read_all() if r.window is None]
    assert only_grid
    assert all(r.total_modules == len(MODULES) for r in only_grid)
    assert all(r.touched_module_count >= 1 for r in only_grid)


def test_the_grid_is_checkpointed_and_resumes_without_fetching_again() -> None:
    first = _Harness(grid=_GRID)
    first.run()
    saved = first.records.read_all()
    resumed = _Harness(grid=_GRID, store=first.records)

    resumed.run()

    assert resumed.scenario.pr_source.requested == [()]  # nada novo para completar
    assert resumed.records.read_all() == saved


def test_the_large_threshold_comes_from_the_configuration() -> None:
    default = _Harness()
    small = _Harness(large_pr_files=1)
    default.run()
    small.run()

    assert not any(r.large for r in default.records.read_all())
    assert all(r.large for r in small.records.read_all())
