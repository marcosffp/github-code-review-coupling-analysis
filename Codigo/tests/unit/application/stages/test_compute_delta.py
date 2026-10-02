from dataclasses import replace
from pathlib import Path

import pytest

from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.application.snapshot_source import SnapshotSource
from revarq.application.stage_options import StageOptions
from revarq.application.stages.compute_delta import ComputeDelta, DeltaInputs
from revarq.application.stages.extract_edges import ExtractEdges
from revarq.domain.errors import PermanentError
from revarq.domain.models.calculation_status import CalculationStatus
from revarq.domain.models.delta_record import DeltaRecord
from revarq.domain.models.edge_record import EdgeRecord
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.ports.repository_checkout import RepositoryCheckout
from tests.fakes.contract_builders import pull_request_record
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.scenario import Scenario
from tests.unit.application.stages.edge_stage_inputs import pull_request_records, roster_of

_TOOL = "grimp 3.9"


class _FailingCheckout:
    """Checkout que falha para um SHA e repassa os demais."""

    def __init__(self, inner: RepositoryCheckout, bad: Sha) -> None:
        self._inner = inner
        self._bad = bad

    def checkout(self, repo: RepoId, sha: Sha) -> Path:
        if sha == self._bad:
            raise PermanentError(f"clone failed for {sha}")
        return self._inner.checkout(repo, sha)

    def tracked_files(self, path: Path) -> tuple[str, ...]:
        return self._inner.tracked_files(path)


class _Harness:
    def __init__(self, scenario: Scenario, touched: tuple[str, ...] = ("utils",)) -> None:
        self.scenario = scenario
        self.prs = pull_request_records(scenario, (1, 2), touched)
        self.unchecked: tuple[str, ...] = ()
        self.edges: InMemoryRecords[EdgeRecord] = InMemoryRecords(self._edge_records())
        self.deltas: InMemoryRecords[DeltaRecord] = InMemoryRecords()
        self.checkout: RepositoryCheckout = scenario.checkout
        self.logger = FakeRunLogger()
        progress_records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
        self.progress = RecordProgressStore(progress_records, progress_records, FakeClock())
        for pr in self.prs:
            self.mark_extracted(pr.parent_sha)
            self.mark_extracted(pr.merge_commit_sha)

    def mark_extracted(self, sha: Sha) -> None:
        unit = f"{self.scenario.repo_id}@{sha}"
        self.progress.mark(ExtractEdges.STAGE, unit, ProgressStatus.OK)

    def _edge_records(self) -> list[EdgeRecord]:
        shas = {sha for pr in self.prs for sha in (pr.parent_sha, pr.merge_commit_sha)}
        return [
            EdgeRecord(self.scenario.repo_id, sha, edge.source, edge.target, _TOOL)
            for sha in sorted(shas, key=str)
            for edge in self.scenario.edges_by_sha[sha]
        ]

    def stage(self) -> ComputeDelta:
        scenario = self.scenario
        inputs = DeltaInputs(
            roster_of(scenario, self.unchecked), InMemoryRecords(self.prs), self.edges
        )
        source = SnapshotSource(self.checkout, lambda _language: scenario.detector)
        return ComputeDelta(inputs, self.deltas, source, progress=self.progress, logger=self.logger)

    def delta_of(self, pr: PullRequestRecord) -> DeltaRecord:
        (found,) = [d for d in self.deltas.read_all() if d.pr_id == pr.pr_id]
        return found


def _unit(pr: PullRequestRecord) -> str:
    return f"{pr.repo_id}#{pr.pr_id}"


def test_computes_the_delta_of_each_sampled_pull_request() -> None:
    harness = _Harness(Scenario())
    # o merge do PR 1 ganha utils -> core: I(utils) passa de 0 para 1/4 (Ca=3, Ce=1)
    extra = EdgeRecord(
        harness.scenario.repo_id,
        harness.prs[0].merge_commit_sha,
        "widgets/utils/main.py",
        "widgets/core/main.py",
        _TOOL,
    )
    harness.edges.overwrite([*harness.edges.read_all(), extra])

    summary = harness.stage().run(StageOptions())

    assert summary.completed == tuple(_unit(pr) for pr in harness.prs)
    first = harness.delta_of(harness.prs[0])
    assert first.status is CalculationStatus.OK
    assert (first.sha_pre, first.sha_pos) == (
        harness.prs[0].parent_sha,
        harness.prs[0].merge_commit_sha,
    )
    assert first.asi_pre == 0.0
    assert first.asi_pos == pytest.approx(0.25)
    assert first.delta_i == pytest.approx(0.25)
    assert first.delta_relative == pytest.approx(0.25)
    assert harness.delta_of(harness.prs[1]).delta_i == 0.0


def test_ignores_pull_requests_outside_the_delta_sample() -> None:
    harness = _Harness(Scenario())
    harness.prs[1] = replace(harness.prs[1], in_delta_sample=False)

    summary = harness.stage().run(StageOptions())

    assert summary.completed == (_unit(harness.prs[0]),)
    assert [d.pr_id for d in harness.deltas.read_all()] == [harness.prs[0].pr_id]


def test_a_commit_not_extracted_writes_a_failure_row_and_fails_the_unit_until_extracted() -> None:
    harness = _Harness(Scenario())
    gone = harness.prs[0].parent_sha
    harness.progress.mark(
        ExtractEdges.STAGE, f"{harness.scenario.repo_id}@{gone}", ProgressStatus.FAILURE
    )

    first = harness.stage().run(StageOptions())

    assert first.failed == (_unit(harness.prs[0]),)
    assert first.completed == (_unit(harness.prs[1]),)
    assert harness.delta_of(harness.prs[0]).status is CalculationStatus.FAILURE
    unit, reason = harness.logger.failures[0]
    assert unit == _unit(harness.prs[0])
    assert f"parent commit {gone}" in reason
    assert "run revarq-extract-edges" in reason

    harness.mark_extracted(gone)
    second = harness.stage().run(StageOptions())

    assert second.completed == (_unit(harness.prs[0]),)
    assert harness.delta_of(harness.prs[0]).status is CalculationStatus.OK


def test_a_commit_extracted_with_zero_edges_is_computed_normally() -> None:
    harness = _Harness(Scenario(), touched=("db",))
    empty = harness.prs[0].parent_sha
    harness.edges.overwrite(r for r in harness.edges.read_all() if r.commit_sha != empty)

    summary = harness.stage().run(StageOptions())

    assert not summary.failed
    assert _unit(harness.prs[0]) in summary.completed
    assert harness.delta_of(harness.prs[0]).status is CalculationStatus.FAILURE
    assert harness.logger.failures == [
        (_unit(harness.prs[0]), "no instability defined for the touched modules at parent commit")
    ]


def test_undefined_instability_names_the_sides_without_it() -> None:
    harness = _Harness(Scenario(), touched=("db",))
    harness.edges.overwrite(
        r for r in harness.edges.read_all() if "db" not in r.source_file + r.target_file
    )

    summary = harness.stage().run(StageOptions())

    assert not summary.failed
    assert harness.delta_of(harness.prs[0]).status is CalculationStatus.FAILURE
    assert len(harness.logger.failures) == len(harness.prs)
    assert harness.logger.failures[0][1].endswith("at parent and merge commit")


def test_logs_the_touched_modules_missing_from_each_layout() -> None:
    harness = _Harness(Scenario(), touched=("utils", "ghost"))

    summary = harness.stage().run(StageOptions())

    assert not summary.failed
    assert harness.delta_of(harness.prs[0]).status is CalculationStatus.OK
    assert len(harness.logger.infos) == len(harness.prs)
    assert harness.logger.infos[0] == (
        f"{_unit(harness.prs[0])}: touched modules missing from the layout: "
        "parent: ghost; merge: ghost"
    )


def test_stays_quiet_when_every_touched_module_is_in_both_layouts() -> None:
    harness = _Harness(Scenario())

    harness.stage().run(StageOptions())

    assert harness.logger.infos == []


def test_a_repeated_pull_request_fails_its_unit_without_writing_a_record() -> None:
    harness = _Harness(Scenario())
    harness.prs = [harness.prs[0], harness.prs[0], harness.prs[1]]

    summary = harness.stage().run(StageOptions())

    repeated = _unit(harness.prs[0])
    assert summary.failed == (repeated,)
    assert summary.completed == (_unit(harness.prs[2]),)
    assert harness.logger.failures == [
        (repeated, f"{repeated}: duplicate pull request in pr_dados")
    ]
    assert [d.pr_id for d in harness.deltas.read_all()] == [harness.prs[2].pr_id]


def test_a_checkout_failure_fails_only_that_unit() -> None:
    harness = _Harness(Scenario())
    harness.checkout = _FailingCheckout(harness.scenario.checkout, harness.prs[1].merge_commit_sha)

    summary = harness.stage().run(StageOptions())

    assert summary.failed == (_unit(harness.prs[1]),)
    assert [d.pr_id for d in harness.deltas.read_all()] == [harness.prs[0].pr_id]


def test_rerun_with_force_replaces_the_records_without_duplicating() -> None:
    harness = _Harness(Scenario())
    harness.stage().run(StageOptions())
    first = sorted(harness.deltas.read_all(), key=repr)

    harness.stage().run(StageOptions(force=True))

    assert sorted(harness.deltas.read_all(), key=repr) == first
    assert len(first) == 2


def test_only_selects_repositories() -> None:
    harness = _Harness(Scenario())

    summary = harness.stage().run(StageOptions(only=frozenset({RepoId("other", "repo")})))

    assert summary.completed == ()
    assert harness.deltas.read_all() == []


def test_an_unchecked_starter_is_skipped_and_logged_while_checked_ones_run() -> None:
    harness = _Harness(Scenario())
    harness.unchecked = ("z/unchecked",)
    harness.prs.append(pull_request_record(9, "z/unchecked", in_delta_sample=True))

    summary = harness.stage().run(StageOptions())

    assert summary.completed == tuple(_unit(pr) for pr in harness.prs[:2])
    assert not summary.failed
    assert [d.pr_id for d in harness.deltas.read_all()] == [pr.pr_id for pr in harness.prs[:2]]
    assert harness.logger.infos == [
        "z__unchecked: skipped, not checked yet (run revarq-check-repo)"
    ]
