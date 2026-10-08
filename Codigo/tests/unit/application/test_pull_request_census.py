from collections import Counter
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta

from revarq.application.pull_request_census import census_of_pull_requests, collection_intervals
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from revarq.domain.rules.window_assigner import WindowAssigner
from tests.fakes.builders import account, changed_file, pull_request

_REPO = RepoId("acme", "widgets")
_START = datetime(2024, 1, 1, tzinfo=UTC)
_SPAN = timedelta(days=100)


def _assigner() -> WindowAssigner:
    releases = [
        ReleaseRecord(_REPO, ReleaseIndex(n), f"v{n}", Sha(f"{n + 1:x}" * 40), _START + _SPAN * n)
        for n in range(4)
    ]
    return WindowAssigner(releases)


def _pr(number: int, window: int, **overrides: object) -> PullRequest:
    merged_at = _START + _SPAN * (window - 1) + timedelta(days=number % 90 + 1)
    fields: dict[str, object] = {
        "number": number,
        "created_at": merged_at - timedelta(days=1),
        "merged_at": merged_at,
        "files": (changed_file("pkg/mod.py"),),
    }
    return pull_request(**{**fields, **overrides})


def _census(prs: Sequence[PullRequest]) -> tuple[tuple[int, int], ...]:
    placed = census_of_pull_requests(prs, _assigner(), "main")
    return tuple((pr.number, window.number) for pr, window, _fixed in placed if window)


def test_every_merged_pull_request_in_the_windows_is_kept_with_its_window() -> None:
    prs = [_pr(1, 1), _pr(2, 2), _pr(3, 2), _pr(4, 3)]

    assert _census(prs) == ((1, 1), (2, 2), (3, 2), (4, 3))


def test_there_is_no_quota_per_window() -> None:
    prs = [_pr(n, 1) for n in range(1, 31)] + [_pr(100, 3)]

    counts = Counter(window for _, window in _census(prs))

    assert counts == {1: 30, 3: 1}


def test_bots_and_pull_requests_without_review_are_kept() -> None:
    bot = _pr(1, 1, author=account("dependabot[bot]", bot=True))
    ghost = _pr(2, 1, author=None)
    tests_only = _pr(3, 2, files=(changed_file("tests/test_a.py"),))

    assert _census([bot, ghost, tests_only]) == ((1, 1), (2, 1), (3, 2))


def test_pull_requests_outside_the_windows_are_left_out() -> None:
    inside = _pr(1, 1)
    before = _pr(2, 1, merged_at=_START - timedelta(days=5), created_at=_START - _SPAN)
    after = _pr(3, 3, merged_at=_START + _SPAN * 4, created_at=_START + _SPAN * 3)

    assert _census([inside, before, after]) == ((1, 1),)


def test_other_bases_and_unmerged_pull_requests_are_left_out() -> None:
    other_base = _pr(1, 1, base_branch="develop")
    unmerged = _pr(2, 1, merged_at=None)
    no_shas = _pr(3, 1, merge_commit_sha=None)

    assert _census([other_base, unmerged, no_shas, _pr(4, 1)]) == ((4, 1),)


def test_the_result_is_ordered_by_number_whatever_the_input_order() -> None:
    prs = [_pr(n, 1 + n % 3) for n in range(1, 10)]

    assert _census(list(reversed(prs))) == _census(prs)
    assert [number for number, _ in _census(prs)] == list(range(1, 10))


def test_without_pull_requests_the_census_is_empty() -> None:
    assert _census([]) == ()


# releases: 2024-01-01 + 100 dias x n (n = 0..3), ou seja, até 2024-10-27
_RELEASES_END = _START + _SPAN * 3
# grade de 3 janelas de 30 dias: (2024-10-03, 2025-01-01]
_GRID = FixedWindowGrid(date(2024, 12, 31), 30, 3)
_GRID_START, _GRID_END = _GRID.span()


def _at(number: int, merged_at: datetime) -> PullRequest:
    return pull_request(
        number=number,
        created_at=merged_at - timedelta(days=1),
        merged_at=merged_at,
        files=(changed_file("pkg/mod.py"),),
    )


def _placed(prs: Sequence[PullRequest]) -> dict[int, tuple[int | None, int | None]]:
    census = census_of_pull_requests(prs, _assigner(), "main", _GRID)
    return {
        pr.number: (None if window is None else window.number, fixed)
        for pr, window, fixed in census
    }


def test_without_a_grid_the_fixed_window_is_always_empty() -> None:
    placed = census_of_pull_requests([_pr(1, 1)], _assigner(), "main")

    assert [fixed for _pr, _window, fixed in placed] == [None]


def test_a_pull_request_in_both_the_release_and_the_fixed_windows_has_both() -> None:
    both = _at(1, _GRID_START + timedelta(days=5))  # 2024-10-08: janela W3 por release e fixa 1

    assert both.merged_at is not None
    assert both.merged_at < _RELEASES_END
    assert _placed([both]) == {1: (3, 1)}


def test_a_pull_request_only_in_the_release_windows_has_an_empty_fixed_window() -> None:
    assert _placed([_at(1, _START + timedelta(days=10))]) == {1: (1, None)}


def test_a_pull_request_only_in_the_grid_has_an_empty_release_window() -> None:
    assert _placed([_at(1, _GRID_END - timedelta(days=1))]) == {1: (None, 3)}


def test_a_pull_request_outside_both_is_not_collected() -> None:
    # a grade distante deixa uma lacuna entre R3 (2024-10-27) e o início dela
    far = FixedWindowGrid(date(2025, 6, 30), 30, 3)
    before = _START - timedelta(days=5)
    gap = _RELEASES_END + timedelta(days=60)
    after = far.span()[1] + timedelta(days=1)

    census = census_of_pull_requests(
        [_at(1, before), _at(2, gap), _at(3, after)], _assigner(), "main", far
    )

    assert census == ()


def test_the_grid_boundaries_are_open_at_the_start_and_closed_at_the_end() -> None:
    at_end = _at(1, _GRID_END)
    at_start = _at(2, _GRID_START)  # pertence à janela anterior, que não existe na grade
    just_after_start = _at(3, _GRID_START + timedelta(seconds=1))

    placed = _placed([at_end, at_start, just_after_start])

    assert placed[1] == (None, 3)
    assert placed[2][1] is None
    assert placed[3][1] == 1


def test_a_pull_request_exactly_at_a_release_keeps_the_release_window_rule() -> None:
    assert _placed([_at(1, _START + _SPAN)]) == {1: (1, None)}


def test_the_result_is_ordered_by_number_and_without_repeats() -> None:
    first, second = _pr(1, 1), _pr(2, 1)

    census = census_of_pull_requests([second, first, first], _assigner(), "main", _GRID)

    assert [pr.number for pr, _, _ in census] == [1, 2]


def _span(start_day: int, end_day: int) -> tuple[datetime, datetime]:
    return _START + timedelta(days=start_day), _START + timedelta(days=end_day)


def test_without_a_grid_only_the_release_interval_is_searched() -> None:
    assert collection_intervals(_span(0, 300), None) == (_span(0, 300),)


def test_overlapping_intervals_become_one_union() -> None:
    grid = FixedWindowGrid(date(2024, 12, 31), 30, 3)
    releases = (_START, _RELEASES_END)

    assert collection_intervals(releases, grid) == ((_START, _GRID_END),)
    assert grid.span() == (_GRID_START, _GRID_END)


def test_touching_intervals_become_one_union() -> None:
    releases = (_START, _GRID_START)

    assert collection_intervals(releases, _GRID) == ((_START, _GRID_END),)


def test_a_grid_inside_the_releases_does_not_widen_the_search() -> None:
    wide = (_START - timedelta(days=500), _GRID_END + timedelta(days=500))

    assert collection_intervals(wide, _GRID) == (wide,)


def test_separate_intervals_are_searched_one_by_one_in_time_order() -> None:
    far_releases = (_START - timedelta(days=900), _START - timedelta(days=700))
    before_grid = collection_intervals(far_releases, _GRID)
    after_grid = collection_intervals(
        (_GRID_END + timedelta(days=10), _GRID_END + timedelta(days=90)), _GRID
    )

    assert before_grid == (far_releases, _GRID.span())
    assert after_grid[0] == _GRID.span()
