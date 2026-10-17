from datetime import UTC, datetime, timedelta

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.module_window_record import ModuleWindowRecord
from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.models.pr_edge_status import PrEdgeStatus
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.snapshot_edge_record import SnapshotEdgeKind, SnapshotEdgeRecord
from revarq.domain.rules.module_window_boundary import WindowSnapshot, module_window_rows
from tests.fakes.contract_builders import pull_request_record
from tests.fakes.pr_edge_builders import failed_pr_edge_row, pr_edge_row
from tests.fakes.snapshot_edge_builders import edge_row

_REPO = RepoId.from_full_name("o/r")
_START = datetime(2024, 1, 1, tzinfo=UTC)
_MODULES = ("a", "b", "c")


def _end(window: int) -> datetime:
    return _START + timedelta(days=30 * window)


def _snapshot(window: int, **counts: int) -> WindowSnapshot:
    files = {name: counts.get(name, 1) for name in _MODULES}
    return WindowSnapshot(window, _end(window), files)


def _between(source: str, target: str, window: int, tag: str = "") -> SnapshotEdgeRecord:
    return edge_row(
        f"{source}/{tag}s.py",
        f"{target}/{tag}t.py",
        window=window,
        source_module=source,
        target_module=target,
    )


def _intra(module: str, window: int) -> SnapshotEdgeRecord:
    return edge_row(
        f"{module}/x.py",
        f"{module}/y.py",
        window=window,
        source_module=module,
        target_module=module,
        kind=SnapshotEdgeKind.INTRA,
    )


def _rows(
    snapshots: list[WindowSnapshot],
    edges: list[SnapshotEdgeRecord],
    pull_requests: list[tuple[int, int | None]] | None = None,
    pr_edges: list[tuple[int, PrEdgeStatus, tuple[str, ...]]] | None = None,
    modules: tuple[str, ...] = _MODULES,
) -> dict[tuple[str, int], ModuleWindowRecord]:
    census = [pull_request_record(pr, fixed_window=window) for pr, window in pull_requests or []]
    responses = [_pr_edge(pr, status, touched) for pr, status, touched in pr_edges or []]
    rows = module_window_rows(
        _REPO, modules, snapshots, edges, pull_requests=census, pr_edges=responses
    )
    return {(row.module, row.window): row for row in rows}


def _pr_edge(pr: int, status: PrEdgeStatus, touched: tuple[str, ...]) -> PullRequestEdgeRecord:
    if status is PrEdgeStatus.FAILURE:
        return failed_pr_edge_row(pr, touched_modules=touched)
    return pr_edge_row(pr, touched_modules=touched)


def test_an_edge_counts_once_for_each_of_its_two_modules() -> None:
    rows = _rows([_snapshot(1)], [_between("a", "b", 1)])

    assert [rows[(name, 1)].boundary for name in _MODULES] == [1, 1, 0]


def test_incoming_and_outgoing_edges_both_count() -> None:
    edges = [_between("a", "b", 1, "1"), _between("c", "a", 1, "2"), _between("a", "c", 1, "3")]

    rows = _rows([_snapshot(1)], edges)

    assert [rows[(name, 1)].boundary for name in _MODULES] == [3, 1, 2]


def test_intra_and_ignored_edges_do_not_count() -> None:
    ignored = edge_row(
        "a/i.py",
        "z/i.py",
        window=1,
        source_module="a",
        target_module=None,
        kind=SnapshotEdgeKind.IGNORED,
    )

    rows = _rows([_snapshot(1)], [_intra("a", 1), ignored])

    assert [rows[(name, 1)].boundary for name in _MODULES] == [0, 0, 0]


def test_a_module_with_no_edges_has_a_zero_row() -> None:
    rows = _rows([_snapshot(1)], [])

    assert [(r.boundary, r.file_count) for r in rows.values()] == [(0, 1)] * 3


def test_the_first_window_with_a_snapshot_has_no_previous_values() -> None:
    row = _rows([_snapshot(1)], [_between("a", "b", 1)])[("a", 1)]

    assert (row.previous_window, row.previous_boundary) == (None, None)
    assert (row.relative_growth, row.absolute_growth, row.growth_per_30_days) == (None,) * 3


def test_growth_is_relative_absolute_and_per_30_days() -> None:
    edges = [_between("a", "b", 1, "1"), _between("a", "b", 2, "1"), _between("a", "c", 2, "2")]

    row = _rows([_snapshot(1), _snapshot(2)], edges)[("a", 2)]

    assert (row.boundary, row.previous_boundary, row.previous_window) == (2, 1, 1)
    assert (row.absolute_growth, row.relative_growth, row.growth_per_30_days) == (1, 1.0, 1.0)


def test_a_shrinking_boundary_gives_negative_growth() -> None:
    edges = [_between("a", "b", 1, "1"), _between("a", "b", 1, "2"), _between("a", "b", 2, "1")]

    row = _rows([_snapshot(1), _snapshot(2)], edges)[("b", 2)]

    assert (row.absolute_growth, row.relative_growth) == (-1, -0.5)


def test_a_previous_b_of_zero_leaves_the_relative_growth_empty() -> None:
    row = _rows([_snapshot(1), _snapshot(2)], [_between("a", "b", 2)])[("a", 2)]

    assert (row.previous_boundary, row.absolute_growth) == (0, 1)
    assert row.relative_growth is None
    assert row.growth_per_30_days == 1.0


def test_a_module_that_appears_later_has_zero_files_before_and_no_relative_growth() -> None:
    snapshots = [_snapshot(1, c=0), _snapshot(2)]

    rows = _rows(snapshots, [_between("a", "c", 2)])

    assert (rows[("c", 1)].file_count, rows[("c", 1)].boundary) == (0, 0)
    assert (rows[("c", 2)].file_count, rows[("c", 2)].boundary) == (1, 1)
    assert rows[("c", 2)].relative_growth is None
    assert rows[("c", 2)].absolute_growth == 1


def test_a_window_without_snapshot_is_skipped_and_the_growth_is_spread_over_the_gap() -> None:
    edges = [_between("a", "b", 1, "1"), _between("a", "b", 4, "1"), _between("a", "b", 4, "2")]
    snapshots = [_snapshot(1), _snapshot(4)]

    rows = _rows(snapshots, edges)

    assert sorted({window for _, window in rows}) == [1, 4]
    row = rows[("a", 4)]
    assert (row.previous_window, row.absolute_growth, row.relative_growth) == (1, 1, 1.0)
    assert row.growth_per_30_days == pytest.approx(1 / 3, abs=1e-4)


def test_edges_of_a_window_without_snapshot_data_are_ignored() -> None:
    rows = _rows([_snapshot(1)], [_between("a", "b", 1), _between("a", "b", 2)])

    assert {window for _, window in rows} == {1}
    assert rows[("a", 1)].boundary == 1


def test_one_row_per_module_and_window_ordered_by_module_then_window() -> None:
    rows = module_window_rows(
        _REPO, _MODULES, [_snapshot(2), _snapshot(1)], [], pull_requests=[], pr_edges=[]
    )

    assert [(r.module, r.window) for r in rows] == [(m, w) for m in _MODULES for w in (1, 2)]


def test_no_modules_means_no_rows() -> None:
    assert module_window_rows(_REPO, (), [_snapshot(1)], [], pull_requests=[], pr_edges=[]) == ()


def test_prs_are_counted_per_window_and_module_when_ok() -> None:
    rows = _rows(
        [_snapshot(1), _snapshot(2)],
        [],
        pull_requests=[(1, 1), (2, 1), (3, 1), (4, 2), (5, None)],
        pr_edges=[
            (1, PrEdgeStatus.OK, ("a", "b")),
            (2, PrEdgeStatus.OK, ("a",)),
            (3, PrEdgeStatus.FAILURE, ("a",)),
            (4, PrEdgeStatus.OK, ("c",)),
            (5, PrEdgeStatus.OK, ("a",)),
        ],
    )

    first = {name: rows[(name, 1)] for name in _MODULES}
    assert [first[name].prs_touching for name in _MODULES] == [2, 1, 0]
    assert {(r.prs_in_window, r.prs_ok_in_window) for r in first.values()} == {(3, 2)}
    assert [rows[(name, 2)].prs_touching for name in _MODULES] == [0, 0, 1]
    second = {
        (rows[(name, 2)].prs_in_window, rows[(name, 2)].prs_ok_in_window) for name in _MODULES
    }
    assert second == {(1, 1)}


def test_a_pr_without_a_response_row_counts_in_the_total_only() -> None:
    rows = _rows([_snapshot(1)], [], pull_requests=[(1, 1)])

    assert (rows[("a", 1)].prs_in_window, rows[("a", 1)].prs_ok_in_window) == (1, 0)


def test_prs_of_a_window_without_snapshot_are_not_reported() -> None:
    rows = _rows(
        [_snapshot(1)], [], pull_requests=[(1, 2)], pr_edges=[(1, PrEdgeStatus.OK, ("a",))]
    )

    assert {window for _, window in rows} == {1}
    assert rows[("a", 1)].prs_in_window == 0


def test_prs_of_other_repositories_are_ignored() -> None:
    other = pull_request_record(9, "x/y", fixed_window=1)
    foreign = pr_edge_row(9, "x/y", touched_modules=("a",))

    rows = module_window_rows(
        _REPO, _MODULES, [_snapshot(1)], [], pull_requests=[other], pr_edges=[foreign]
    )

    assert {row.prs_in_window for row in rows} == {0}


def test_a_snapshot_missing_a_layout_module_is_an_error() -> None:
    snapshot = WindowSnapshot(1, _end(1), {"a": 1, "b": 1})

    with pytest.raises(ContractViolation, match="module c"):
        module_window_rows(_REPO, _MODULES, [snapshot], [], pull_requests=[], pr_edges=[])


def test_an_edge_to_a_module_outside_the_layout_is_an_error() -> None:
    with pytest.raises(ContractViolation, match="not in the layout"):
        _rows([_snapshot(1)], [_between("a", "zzz", 1)])


def test_snapshots_must_have_distinct_windows() -> None:
    with pytest.raises(ContractViolation, match="twice"):
        _rows([_snapshot(1), _snapshot(1)], [])


def test_snapshot_ends_must_grow_with_the_window() -> None:
    backwards = WindowSnapshot(2, _end(0), dict.fromkeys(_MODULES, 1))

    with pytest.raises(ContractViolation, match="end"):
        _rows([_snapshot(1), backwards], [])


def test_in_the_calendar_the_snapshot_row_counts_the_prs_of_the_window_that_just_ended() -> None:
    # o snapshot w é o S_{w-1}: o fim da janela de PRs w - 1
    snapshots = [_snapshot(1, a=1, b=1, c=1), _snapshot(2, a=1, b=1, c=1)]
    census = [pull_request_record(1, fixed_window=1), pull_request_record(2, fixed_window=1)]
    responses = [_pr_edge(1, PrEdgeStatus.OK, ("a",)), _pr_edge(2, PrEdgeStatus.OK, ("a", "b"))]

    rows = module_window_rows(
        _REPO,
        _MODULES,
        snapshots,
        [],
        pull_requests=census,
        pr_edges=responses,
        pr_window_offset=1,
    )
    by_key = {(row.module, row.window): row for row in rows}

    assert by_key[("a", 1)].prs_in_window == 0  # S_0: ainda não houve PR
    assert (by_key[("a", 2)].prs_in_window, by_key[("a", 2)].prs_touching) == (2, 2)
    assert by_key[("b", 2)].prs_touching == 1
