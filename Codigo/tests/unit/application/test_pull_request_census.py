from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from revarq.application.pull_request_census import census_of_pull_requests
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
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
    return tuple((pr.number, window.number) for pr, window in placed)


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
