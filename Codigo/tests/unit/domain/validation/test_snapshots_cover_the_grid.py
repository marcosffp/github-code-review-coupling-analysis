from datetime import date, datetime, timedelta

from revarq.domain.models.snapshot_record import SnapshotRecord
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from revarq.domain.validation.default_rules import default_validation_rules
from revarq.domain.validation.snapshots_cover_the_grid import SnapshotsCoverTheGrid
from tests.fakes.contract_builders import dataset, repo, repository, sha

_GRID = FixedWindowGrid(date(2024, 3, 31), 30, 3)
_REPO = repo("o/r")


def _row(
    window: int,
    char: str | None,
    days_before_end: int = 1,
    *,
    window_end: datetime | None = None,
) -> SnapshotRecord:
    end = _GRID.snapshot_moment(window)
    return SnapshotRecord(
        repo_id=_REPO,
        window=window,
        window_end=window_end or end,
        sha=None if char is None else sha(char),
        committed_at=None if char is None else end - timedelta(days=days_before_end),
        reason="no commit yet" if char is None else None,
    )


def _check(rows: list[SnapshotRecord], grid: FixedWindowGrid | None = _GRID) -> list[str]:
    data = dataset(repositories=(repository("o/r"),), snapshots=tuple(rows))
    return [f"{v.key}: {v.message}" for v in SnapshotsCoverTheGrid(grid).check(data)]


def _same_commit(first: SnapshotRecord, window: int) -> SnapshotRecord:
    """Outra janela apontando para o mesmo commit (repositório parado)."""
    return SnapshotRecord(
        _REPO, window, _GRID.snapshot_moment(window), first.sha, first.committed_at, None
    )


def test_a_full_grid_of_distinct_commits_passes() -> None:
    assert _check([_row(1, "a", 20), _row(2, "b", 10), _row(3, "c")]) == []


def test_a_stopped_repository_repeats_the_same_sha_in_consecutive_windows() -> None:
    first = _row(1, "a", 20)

    assert _check([first, _same_commit(first, 2), _same_commit(first, 3)]) == []


def test_a_repository_younger_than_the_early_windows_may_start_empty() -> None:
    assert _check([_row(1, None), _row(2, None), _row(3, "a")]) == []


def test_a_missing_window_is_reported() -> None:
    assert _check([_row(1, "a", 20), _row(3, "c")]) == ["o__r@W02: snapshot is missing"]


def test_a_window_beyond_the_grid_is_reported() -> None:
    last = _GRID.snapshot_moment(3)
    extra = SnapshotRecord(_REPO, 4, last + timedelta(days=30), sha("d"), last, None)
    rows = [_row(1, "a", 30), _row(2, "b", 20), _row(3, "c", 10), extra]

    assert _check(rows) == ["o__r@W04: window is beyond the grid"]


def test_data_fim_must_be_the_end_of_the_window() -> None:
    wrong = _row(2, "b", 10, window_end=_GRID.snapshot_moment(2) + timedelta(days=1))

    messages = _check([_row(1, "a", 20), wrong, _row(3, "c")])

    assert messages == ["o__r@W02: data_fim differs from the end of the window"]


def test_a_roster_repository_without_rows_is_reported_once_the_stage_ran() -> None:
    data = dataset(
        repositories=(repository("o/r"), repository("o/other")),
        snapshots=(_row(1, "a", 20), _row(2, "b", 10), _row(3, "c")),
    )

    violations = SnapshotsCoverTheGrid(_GRID).check(data)

    assert [v.key for v in violations] == ["o__other@W01", "o__other@W02", "o__other@W03"]


def test_without_any_row_or_without_a_grid_coverage_is_not_required() -> None:
    assert _check([]) == []
    assert _check([_row(1, "a", 20)], grid=None) == []


def test_commit_dates_cannot_go_back_in_time() -> None:
    messages = _check([_row(1, "a", 5), _row(2, "b", 45), _row(3, "c")], grid=None)

    assert messages == ["o__r@W02: commit date goes back in time"]


def test_a_sha_cannot_come_back_after_another() -> None:
    first = _row(1, "a", 25)

    messages = _check([first, _row(2, "b", 20), _same_commit(first, 3)], grid=None)

    assert any("sha already used in W01" in message for message in messages)


def test_a_window_cannot_become_empty_after_a_commit() -> None:
    messages = _check([_row(1, "a", 20), _row(2, None), _row(3, "c")], grid=None)

    assert messages == ["o__r@W02: window is empty after an earlier window had a commit"]


def test_the_rule_is_part_of_the_default_rules() -> None:
    codes = [rule.code for rule in default_validation_rules(_GRID)]

    assert "snapshots_cover_the_grid" in codes
