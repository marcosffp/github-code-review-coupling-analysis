import threading
from collections.abc import Callable
from datetime import date, datetime, timedelta

import pytest

from revarq.application.stage_options import StageOptions
from revarq.application.stages.collect_snapshots import (
    NO_COMMIT_REASON,
    STAGE,
    CollectSnapshots,
    snapshot_unit,
)
from revarq.application.unit_of_work import RunSummary
from revarq.domain.models.commit_point import CommitPoint
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.models.sha import Sha
from revarq.domain.models.snapshot_record import SnapshotRecord
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from tests.fakes.fake_snapshot_source import FakeWindowCommitSource
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.synchronized_ports import SharedPorts, synchronized_reader, synchronized_writer

# grade de 3 janelas de 30 dias que termina em 2024-03-31: limite 2024-04-01T00:00Z
_GRID = FixedWindowGrid(date(2024, 3, 31), 30, 3)
_END_1, _END_2, _END_3 = (_GRID.snapshot_moment(k) for k in (1, 2, 3))
_REPOS = [RepoId("acme", f"repo-{number}") for number in range(6)]
_BARRIER_TIMEOUT = 5.0


def _commit(char: str, moment: datetime) -> CommitPoint:
    return CommitPoint(Sha(char * 40), moment)


class _Harness:
    def __init__(
        self,
        histories: dict[RepoId, list[CommitPoint]],
        *,
        failing: frozenset[RepoId] = frozenset(),
        reserve: frozenset[RepoId] = frozenset(),
        on_call: Callable[[RepoId], None] | None = None,
    ) -> None:
        self.roster = InMemoryRecords(
            RepositoryRecord(
                repo,
                Member.P1,
                Language.PYTHON,
                RepositoryStatus.RESERVE if repo in reserve else RepositoryStatus.STARTER,
            )
            for repo in histories
        )
        self.source = FakeWindowCommitSource(histories, failing=failing, on_call=on_call)
        self.snapshots: InMemoryRecords[SnapshotRecord] = InMemoryRecords()
        self.shared = SharedPorts()
        self.stage = CollectSnapshots(
            roster_reader=synchronized_reader(self.roster),
            source=self.source,
            grid=_GRID,
            writer=synchronized_writer(self.snapshots),
            progress=self.shared.progress,
            logger=self.shared.logger,
        )

    def rows(self) -> list[SnapshotRecord]:
        return sorted(self.snapshots.read_all(), key=lambda row: (row.repo_id.value, row.window))


def test_unit_name_is_repository_and_zero_padded_window() -> None:
    assert snapshot_unit(RepoId("acme", "widgets"), 3) == "acme__widgets@W03"
    assert STAGE == "collect-snapshots"


def test_writes_one_row_per_window_with_the_last_commit_up_to_its_end() -> None:
    repo = _REPOS[0]
    history = [
        _commit("1", _END_1 - timedelta(days=5)),
        _commit("2", _END_1 + timedelta(days=3)),
        _commit("3", _END_2 + timedelta(days=1)),
    ]
    harness = _Harness({repo: history})

    summary = harness.stage.run(StageOptions())

    assert summary.completed == tuple(snapshot_unit(repo, k) for k in (1, 2, 3))
    assert [(row.window, row.sha, row.window_end) for row in harness.rows()] == [
        (1, Sha("1" * 40), _END_1),
        (2, Sha("2" * 40), _END_2),
        (3, Sha("3" * 40), _END_3),
    ]
    assert all(row.reason is None for row in harness.rows())


def test_a_commit_exactly_at_the_window_end_belongs_to_that_window() -> None:
    repo = _REPOS[0]
    harness = _Harness({repo: [_commit("a", _END_1), _commit("b", _END_2)]})

    harness.stage.run(StageOptions())

    shas = [row.sha for row in harness.rows()]
    assert shas == [Sha("a" * 40), Sha("b" * 40), Sha("b" * 40)]


def test_a_commit_one_second_after_the_end_goes_to_the_next_window() -> None:
    repo = _REPOS[0]
    after = _END_1 + timedelta(seconds=1)
    harness = _Harness({repo: [_commit("a", _END_1 - timedelta(days=1)), _commit("b", after)]})

    harness.stage.run(StageOptions())

    assert [row.sha for row in harness.rows()][:2] == [Sha("a" * 40), Sha("b" * 40)]


def test_two_commits_in_the_same_day_pick_the_later_one() -> None:
    repo = _REPOS[0]
    morning = _END_2 - timedelta(hours=20)
    evening = _END_2 - timedelta(hours=2)
    harness = _Harness({repo: [_commit("a", morning), _commit("b", evening)]})

    harness.stage.run(StageOptions())

    assert harness.rows()[1].sha == Sha("b" * 40)
    assert harness.rows()[1].committed_at == evening


def test_a_repository_younger_than_the_window_gets_an_empty_sha_and_a_reason() -> None:
    repo = _REPOS[0]
    harness = _Harness({repo: [_commit("a", _END_2 + timedelta(days=2))]})

    summary = harness.stage.run(StageOptions())

    first = harness.rows()[0]
    assert (first.sha, first.committed_at, first.reason) == (None, None, NO_COMMIT_REASON)
    assert not summary.has_failures
    assert harness.rows()[2].sha == Sha("a" * 40)


def test_a_repository_without_any_commit_is_all_empty_and_does_not_fail() -> None:
    harness = _Harness({_REPOS[0]: []})

    summary = harness.stage.run(StageOptions())

    assert len(summary.completed) == 3
    assert [row.sha for row in harness.rows()] == [None, None, None]


def test_reserves_are_included_and_only_selects_a_repository() -> None:
    histories = {repo: [_commit("a", _END_1)] for repo in _REPOS[:3]}
    harness = _Harness(histories, reserve=frozenset({_REPOS[2]}))

    harness.stage.run(StageOptions(only=frozenset({_REPOS[2]})))

    assert {row.repo_id for row in harness.rows()} == {_REPOS[2]}
    assert {repo for repo, _ in harness.source.calls} == {_REPOS[2]}


def test_resume_skips_completed_units_and_force_redoes_them() -> None:
    harness = _Harness({_REPOS[0]: [_commit("a", _END_1)]})
    harness.stage.run(StageOptions())

    second = harness.stage.run(StageOptions())
    assert len(second.skipped) == 3
    assert len(harness.source.calls) == 3

    forced = harness.stage.run(StageOptions(force=True))
    assert len(forced.completed) == 3
    assert len(harness.source.calls) == 6
    assert len(harness.rows()) == 3


def test_resume_after_a_failure_redoes_only_the_failed_repository() -> None:
    histories = {repo: [_commit("a", _END_1)] for repo in _REPOS[:2]}
    broken = _Harness(histories, failing=frozenset({_REPOS[1]}))
    first = broken.stage.run(StageOptions())
    assert first.failed == tuple(snapshot_unit(_REPOS[1], k) for k in (1, 2, 3))
    assert {row.repo_id for row in broken.rows()} == {_REPOS[0]}

    healed = FakeWindowCommitSource(histories)
    stage = CollectSnapshots(
        roster_reader=synchronized_reader(broken.roster),
        source=healed,
        grid=_GRID,
        writer=synchronized_writer(broken.snapshots),
        progress=broken.shared.progress,
        logger=broken.shared.logger,
    )
    second = stage.run(StageOptions())

    assert len(second.skipped) == 3
    assert len(second.completed) == 3
    assert {repo for repo, _ in healed.calls} == {_REPOS[1]}
    assert len(broken.rows()) == 6


def _histories() -> dict[RepoId, list[CommitPoint]]:
    return {
        repo: [_commit(str(index + 1), _END_1 - timedelta(days=index)), _commit("f", _END_3)]
        for index, repo in enumerate(_REPOS)
    }


def _run(jobs: int) -> tuple[RunSummary, _Harness]:
    harness = _Harness(_histories(), failing=frozenset({_REPOS[4]}))
    return harness.stage.run(StageOptions(jobs=jobs)), harness


def test_jobs_1_and_jobs_4_produce_the_same_data() -> None:
    serial_summary, serial = _run(1)
    parallel_summary, parallel = _run(4)

    assert parallel_summary == serial_summary
    assert parallel.rows() == serial.rows()
    assert parallel.shared.progress_snapshot() == serial.shared.progress_snapshot()
    assert parallel.shared.failure_snapshot() == serial.shared.failure_snapshot()
    assert len(parallel.rows()) == 5 * 3


def test_different_repositories_run_at_the_same_time() -> None:
    barrier = threading.Barrier(3, timeout=_BARRIER_TIMEOUT)
    histories = {repo: [_commit("a", _END_1)] for repo in _REPOS[:3]}

    def meet(_repo: RepoId) -> None:
        barrier.wait()

    harness = _Harness(histories, on_call=meet)

    summary = harness.stage.run(StageOptions(jobs=3))

    assert len(summary.completed) == 9  # a barreira só abre se 3 repositórios chegam juntos


@pytest.mark.parametrize("jobs", [1, 3])
def test_windows_of_one_repository_run_in_order(jobs: int) -> None:
    harness = _Harness({_REPOS[0]: [_commit("a", _END_1)]})

    harness.stage.run(StageOptions(jobs=jobs))

    assert [moment for _repo, moment in harness.source.calls] == [_END_1, _END_2, _END_3]
