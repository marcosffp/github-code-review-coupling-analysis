from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.application.stage_options import StageOptions
from revarq.application.stages.aggregate_module_windows import (
    STAGE,
    AggregateModuleWindows,
    ModuleWindowInputs,
)
from revarq.domain.models.module_window_record import ModuleWindowRecord
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.models.snapshot_edge_record import SnapshotEdgeKind, SnapshotEdgeRecord
from tests.fakes.contract_builders import pull_request_record, repository, snapshot_row
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.module_builders import module_row
from tests.fakes.pr_edge_builders import failed_pr_edge_row, pr_edge_row
from tests.fakes.snapshot_edge_builders import edge_row, module_count_row

_A = "acme/a"
_B = "acme/b"


def _between(
    full_name: str, window: int, source: str = "m1", target: str = "m2", tag: str = ""
) -> SnapshotEdgeRecord:
    return edge_row(
        f"{source}/{tag}s.py",
        f"{target}/{tag}t.py",
        full_name,
        window,
        source_module=source,
        target_module=target,
        kind=SnapshotEdgeKind.BETWEEN,
    )


class _Harness:
    def __init__(self) -> None:
        self.roster = InMemoryRecords([repository(_A), repository(_B), repository("acme/res")])
        self.snapshots = InMemoryRecords(
            [snapshot_row(w, name) for name in (_A, _B) for w in (1, 2, 3)]
        )
        self.modules = InMemoryRecords(
            [module_row(m, name, root=m) for name in (_A, _B) for m in ("m1", "m2")]
        )
        self.module_counts = InMemoryRecords(
            [
                module_count_row(m, 2, name, w)
                for name in (_A, _B)
                for w in (1, 2, 3)
                for m in ("m1", "m2")
            ]
        )
        self.edges = InMemoryRecords(
            [
                _between(_A, 1),
                _between(_A, 2, tag="x"),
                _between(_A, 2, tag="y"),
                _between(_A, 3, tag="x"),
                _between(_B, 1),
            ]
        )
        self.pull_requests = InMemoryRecords(
            [pull_request_record(1, _A, fixed_window=2), pull_request_record(2, _A, fixed_window=2)]
        )
        self.pr_edges = InMemoryRecords(
            [pr_edge_row(1, _A, touched_modules=("m1",)), failed_pr_edge_row(2, _A)]
        )
        self.output: InMemoryRecords[ModuleWindowRecord] = InMemoryRecords()
        self.logger = FakeRunLogger()
        records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
        self.progress = RecordProgressStore(records, records, FakeClock())

    def stage(self) -> AggregateModuleWindows:
        inputs = ModuleWindowInputs(
            roster=self.roster,
            snapshots=self.snapshots,
            modules=self.modules,
            module_counts=self.module_counts,
            edges=self.edges,
            pull_requests=self.pull_requests,
            pr_edges=self.pr_edges,
        )
        return AggregateModuleWindows(
            inputs, self.output, progress=self.progress, logger=self.logger
        )

    def rows(self, repo: str = _A) -> dict[tuple[str, int], ModuleWindowRecord]:
        wanted = RepoId.from_full_name(repo)
        return {(r.module, r.window): r for r in self.output.read_all() if r.repo_id == wanted}


def test_one_unit_per_repository_with_snapshot_data() -> None:
    harness = _Harness()

    summary = harness.stage().run(StageOptions())

    assert summary.completed == ("acme__a", "acme__b")
    assert not summary.failed
    assert STAGE == "aggregate-module-windows"


def test_a_repository_without_snapshot_modules_is_skipped_and_logged() -> None:
    harness = _Harness()
    harness.roster = InMemoryRecords([repository(_A), repository("acme/none")])

    summary = harness.stage().run(StageOptions())

    assert summary.completed == ("acme__a",)
    assert any("acme__none" in line and "skipped" in line for line in harness.logger.infos)


def test_only_accepted_repositories_are_processed() -> None:
    harness = _Harness()
    harness.roster = InMemoryRecords(
        [repository(_A), repository(_B, status=RepositoryStatus.REJECTED)]
    )

    summary = harness.stage().run(StageOptions())

    assert summary.completed == ("acme__a",)


def test_the_rows_hold_boundary_growth_and_pr_counts() -> None:
    harness = _Harness()

    harness.stage().run(StageOptions())

    rows = harness.rows()
    assert len(rows) == 6
    second = rows[("m1", 2)]
    assert (second.boundary, second.previous_boundary, second.absolute_growth) == (2, 1, 1)
    assert (second.relative_growth, second.growth_per_30_days) == (1.0, 1.0)
    assert (second.prs_touching, second.prs_ok_in_window, second.prs_in_window) == (1, 1, 2)
    assert rows[("m2", 2)].prs_touching == 0
    assert rows[("m1", 3)].absolute_growth == -1


def test_the_other_repository_is_not_mixed_in() -> None:
    harness = _Harness()

    harness.stage().run(StageOptions())

    assert [r.boundary for r in harness.rows(_B).values() if r.window == 1] == [1, 1]
    assert {r.boundary for r in harness.rows(_B).values() if r.window == 2} == {0}


def test_only_selects_repositories_and_rerunning_replaces_the_rows() -> None:
    harness = _Harness()
    only = StageOptions(only=frozenset({RepoId.from_full_name(_B)}))

    harness.stage().run(only)
    assert harness.rows(_A) == {}

    harness.stage().run(StageOptions(force=True))
    harness.stage().run(StageOptions(force=True))
    assert len(harness.rows(_A)) == 6
    assert len(harness.output.read_all()) == 12


def test_a_completed_repository_is_skipped_unless_forced() -> None:
    harness = _Harness()
    harness.stage().run(StageOptions())

    again = harness.stage().run(StageOptions())
    forced = harness.stage().run(StageOptions(force=True))

    assert again.skipped == ("acme__a", "acme__b")
    assert not again.completed
    assert forced.completed == ("acme__a", "acme__b")


def test_a_broken_repository_fails_only_its_unit() -> None:
    harness = _Harness()
    harness.snapshots = InMemoryRecords(
        [snapshot_row(w, _A) for w in (1, 2, 3)] + [snapshot_row(1, _B)]
    )

    summary = harness.stage().run(StageOptions())

    assert summary.failed == ("acme__b",)
    assert summary.completed == ("acme__a",)
    assert harness.rows(_B) == {}
    assert harness.progress.status_of(STAGE, "acme__a") is ProgressStatus.OK
    assert harness.progress.status_of(STAGE, "acme__b") is ProgressStatus.FAILURE


def test_a_layout_module_missing_from_a_snapshot_fails_the_unit_with_a_hint() -> None:
    harness = _Harness()
    harness.modules = InMemoryRecords([module_row(m, _A, root=m) for m in ("m1", "m2", "m3")])

    summary = harness.stage().run(StageOptions())

    assert "acme__a" in summary.failed
    assert any("extract-snapshot-edges" in reason for _, reason in harness.logger.failures)
