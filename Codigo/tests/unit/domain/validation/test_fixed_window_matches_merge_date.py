from datetime import date, datetime, timedelta, timezone
from typing import Any

from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.window_index import WindowIndex
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from revarq.domain.study.calendar import STUDY_CALENDAR as CAL
from revarq.domain.validation.fixed_window_matches_merge_date import FixedWindowMatchesMergeDate
from tests.fakes.contract_builders import dataset, pull_request_record

_GRID = FixedWindowGrid(date(2024, 3, 31), 30, 3)  # (2024-01-02, 2024-04-01]
_START, _END = _GRID.span()
_INSIDE = _GRID.snapshot_moment(2) - timedelta(days=3)  # janela 2
_OUTSIDE = _END + timedelta(days=5)


def _pr(number: int, merged_at: datetime, **overrides: Any) -> PullRequestRecord:
    created_at = merged_at - timedelta(days=1)
    return pull_request_record(number, merged_at=merged_at, created_at=created_at, **overrides)


def _check(*prs: PullRequestRecord, grid: FixedWindowGrid | None = _GRID) -> list[str]:
    data = dataset(pull_requests=prs)
    return [f"{v.key}: {v.message}" for v in FixedWindowMatchesMergeDate(grid).check(data)]


def test_a_pull_request_with_the_right_fixed_window_passes() -> None:
    assert _check(_pr(1, _INSIDE, fixed_window=2)) == []


def test_a_wrong_fixed_window_is_reported() -> None:
    assert _check(_pr(1, _INSIDE, fixed_window=3)) == [
        "o__r#1: fixed window is W03, the grid gives W02"
    ]


def test_a_missing_fixed_window_inside_the_grid_is_reported() -> None:
    assert _check(_pr(1, _INSIDE, fixed_window=None)) == [
        "o__r#1: fixed window is empty, the grid gives W02"
    ]


def test_a_fixed_window_outside_the_grid_is_reported() -> None:
    assert _check(_pr(1, _OUTSIDE, fixed_window=3)) == [
        "o__r#1: fixed window is W03, the grid gives empty"
    ]


def test_the_boundary_instants_follow_the_open_closed_convention() -> None:
    at_end = _pr(1, _END, fixed_window=3)
    just_after_start = _pr(2, _START + timedelta(seconds=1), fixed_window=1)
    at_start = _pr(3, _START, fixed_window=None)  # o início exclusivo fica fora da grade

    assert _check(at_end, just_after_start, at_start) == []
    assert _check(_pr(4, _START, fixed_window=1)) == [
        "o__r#4: fixed window is W01, the grid gives empty"
    ]


def test_a_pull_request_outside_the_grid_needs_a_release_window() -> None:
    assert _check(_pr(1, _OUTSIDE, fixed_window=None, window=None)) == [
        "o__r#1: pull request is outside both the release windows and the fixed grid"
    ]
    assert _check(_pr(2, _OUTSIDE, fixed_window=None, window=WindowIndex(1))) == []


def test_without_a_grid_nothing_is_checked() -> None:
    assert _check(_pr(1, _INSIDE, fixed_window=9, window=None), grid=None) == []


def test_offset_instants_are_compared_in_utc() -> None:
    local = datetime(2024, 3, 31, 21, 0, tzinfo=timezone(timedelta(hours=-3)))  # = _END

    assert _check(_pr(1, local, fixed_window=3)) == []


def test_the_v13_calendar_checks_the_90_day_windows_and_accepts_the_41_day_remainder() -> None:
    inside = CAL.bounds(3)[0] + timedelta(days=1)
    remainder = CAL.remainder_bounds()[0] + timedelta(days=2)

    def check(*prs: PullRequestRecord) -> list[str]:
        rule = FixedWindowMatchesMergeDate(CAL, allow_unwindowed=True)
        return [f"{v.key}: {v.message}" for v in rule.check(dataset(pull_requests=prs))]

    assert check(_pr(1, inside, fixed_window=3, window=None)) == []
    assert check(_pr(2, remainder, fixed_window=None, window=None)) == []  # sem janela, é legítimo
    assert check(_pr(3, inside, fixed_window=4, window=None)) == [
        "o__r#3: fixed window is W04, the grid gives W03"
    ]
    # a grade antiga continua exigindo ao menos uma janela
    assert FixedWindowMatchesMergeDate(CAL).check(
        dataset(pull_requests=[_pr(4, remainder, fixed_window=None, window=None)])
    )
