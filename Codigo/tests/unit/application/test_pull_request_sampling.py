from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from revarq.application.eligibility_chain import eligibility_chain
from revarq.application.pull_request_sampling import sample_pull_requests
from revarq.domain.models.language import Language
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.window_index import WindowIndex
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.production_files import production_files_for
from revarq.domain.rules.window_assigner import WindowAssigner
from revarq.domain.sampling.seeded_sampler import SeededSampler
from revarq.domain.sampling.window_quota_sampler import WindowQuotaSampler
from tests.fakes.builders import account, changed_file, pull_request, review

_REPO = RepoId("acme", "widgets")
_START = datetime(2024, 1, 1, tzinfo=UTC)
_SPAN = timedelta(days=100)
_ELIGIBILITY = eligibility_chain("main", BotDetector(), production_files_for(Language.PYTHON))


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
        "reviews": (review("bob", merged_at),),
        "files": (changed_file("pkg/mod.py"),),
    }
    return pull_request(**{**fields, **overrides})


def _prs(per_window: Sequence[int]) -> list[PullRequest]:
    prs: list[PullRequest] = []
    for window, count in enumerate(per_window, 1):
        prs.extend(_pr(len(prs) + n + 1, window) for n in range(count))
    return prs


def _sample(prs: Sequence[PullRequest], total: int, seed: int = 7) -> tuple[tuple[int, int], ...]:
    chosen = sample_pull_requests(prs, _assigner(), _ELIGIBILITY, SeededSampler(seed), _REPO, total)
    return tuple((pr.number, window.number) for pr, window in chosen)


def test_is_deterministic_for_the_same_seed_and_independent_of_input_order() -> None:
    prs = _prs([10, 10, 10])

    assert _sample(prs, 6) == _sample(prs, 6)
    assert _sample(prs, 6) == _sample(list(reversed(prs)), 6)


def test_a_different_seed_changes_the_draw() -> None:
    prs = _prs([20, 20, 20])

    assert _sample(prs, 6, seed=1) != _sample(prs, 6, seed=2)


def test_takes_an_equal_quota_from_each_window() -> None:
    chosen = _sample(_prs([10, 10, 10]), 9)

    assert Counter(window for _, window in chosen) == {1: 3, 2: 3, 3: 3}


def test_the_chosen_window_is_the_one_of_the_pull_request() -> None:
    prs = _prs([5, 5, 5])
    by_number = {pr.number: n // 5 + 1 for n, pr in enumerate(prs)}

    assert all(by_number[number] == window for number, window in _sample(prs, 6))


def test_a_short_window_is_completed_by_the_others() -> None:
    chosen = _sample(_prs([1, 10, 10]), 9)

    counts = Counter(window for _, window in chosen)
    assert counts[1] == 1
    assert sum(counts.values()) == 9


def test_takes_every_eligible_pull_request_when_there_are_fewer_than_the_total() -> None:
    assert len(_sample(_prs([2, 2, 2]), 20)) == 6


def test_ineligible_pull_requests_are_left_out() -> None:
    prs = _prs([3, 3, 3])
    bot = _pr(100, 1, author=account("ci", bot=True))
    tests_only = _pr(101, 2, files=(changed_file("tests/test_a.py"),))

    numbers = {number for number, _ in _sample([*prs, bot, tests_only], 20)}

    assert numbers == {pr.number for pr in prs}


def test_pull_requests_outside_the_windows_are_left_out() -> None:
    inside = _prs([3, 3, 3])
    before = _pr(100, 1, merged_at=_START - timedelta(days=5), created_at=_START - _SPAN)
    after = _pr(101, 3, merged_at=_START + _SPAN * 4, created_at=_START + _SPAN * 3)

    numbers = {number for number, _ in _sample([*inside, before, after], 20)}

    assert numbers == {pr.number for pr in inside}


def test_the_result_is_ordered_by_pull_request_number() -> None:
    numbers = [number for number, _ in _sample(_prs([10, 10, 10]), 9)]

    assert numbers == sorted(numbers)


def test_without_pull_requests_the_sample_is_empty() -> None:
    assert _sample([], 20) == ()


def test_an_empty_window_keeps_its_quota_share_and_the_others_fill_the_rest() -> None:
    prs = _prs([0, 10, 10])
    by_window = {
        WindowIndex(1): [],
        WindowIndex(2): [(pr, WindowIndex(2)) for pr in prs[:10]],
        WindowIndex(3): [(pr, WindowIndex(3)) for pr in prs[10:]],
    }
    expected = WindowQuotaSampler(SeededSampler(7).derive("prs:acme__widgets")).sample(by_window, 9)

    chosen = _sample(prs, 9)

    assert chosen == tuple(sorted((pr.number, window.number) for pr, window in expected))
    assert len(chosen) == 9
    assert Counter(window for _, window in chosen)[2] >= 3  # quota 9 // 3 windows


def test_the_draw_uses_the_prs_label_derived_per_repository() -> None:
    prs = _prs([10, 10, 10])
    by_window = {
        WindowIndex(w): [(pr, WindowIndex(w)) for pr in prs[(w - 1) * 10 : w * 10]]
        for w in (1, 2, 3)
    }
    expected = WindowQuotaSampler(SeededSampler(7).derive("prs:acme__widgets")).sample(by_window, 6)

    assert _sample(prs, 6) == tuple(sorted((pr.number, window.number) for pr, window in expected))
