from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from revarq.domain.review_activity.iterations import count_iterations
from revarq.domain.rules.bot_detector import BotDetector
from tests.fakes.builders import commit, pull_request, review

_REVIEW_AT = datetime(2024, 1, 2, tzinfo=UTC)
_BOTS = BotDetector()


def _hours(offset: int) -> datetime:
    return _REVIEW_AT + timedelta(hours=offset)


def test_commits_strictly_after_first_human_review_count() -> None:
    pr = pull_request(
        reviews=[review("bob", _REVIEW_AT)],
        commits=[
            commit(_hours(-2)),
            commit(_hours(-1)),
            commit(_hours(1)),
            commit(_hours(2)),
            commit(_hours(3)),
        ],
    )

    assert count_iterations(pr, _BOTS) == 3


def test_without_review_there_are_no_iterations() -> None:
    pr = pull_request(commits=[commit(_hours(1))])

    assert count_iterations(pr, _BOTS) == 0


def test_bot_review_is_not_the_first_review() -> None:
    pr = pull_request(
        reviews=[review("dependabot[bot]", _hours(-5)), review("bob", _REVIEW_AT)],
        commits=[commit(_hours(-4)), commit(_hours(1))],
    )

    assert count_iterations(pr, _BOTS) == 1


def test_only_bot_reviews_give_zero() -> None:
    pr = pull_request(
        reviews=[review("ci[bot]", _REVIEW_AT)],
        commits=[commit(_hours(1))],
    )

    assert count_iterations(pr, _BOTS) == 0


def test_commit_at_the_review_instant_does_not_count() -> None:
    pr = pull_request(
        reviews=[review("bob", _REVIEW_AT)],
        commits=[commit(_REVIEW_AT), commit(_REVIEW_AT + timedelta(seconds=1))],
    )

    assert count_iterations(pr, _BOTS) == 1


def test_earliest_human_review_is_used_regardless_of_order() -> None:
    pr = pull_request(
        reviews=[review("carol", _hours(5)), review("bob", _REVIEW_AT)],
        commits=[commit(_hours(1)), commit(_hours(6))],
    )

    assert count_iterations(pr, _BOTS) == 2


def test_author_own_review_does_not_start_the_count() -> None:
    pr = pull_request(
        reviews=[review("alice", _REVIEW_AT)],
        commits=[commit(_hours(1))],
    )

    assert count_iterations(pr, _BOTS) == 0


def test_author_exclusion_ignores_case() -> None:
    pr = pull_request(
        reviews=[review("ALICE", _hours(-3)), review("bob", _REVIEW_AT)],
        commits=[commit(_hours(-2)), commit(_hours(1))],
    )

    assert count_iterations(pr, _BOTS) == 1


def test_ghost_review_is_not_a_human_review() -> None:
    pr = pull_request(reviews=[review(None, _REVIEW_AT)], commits=[commit(_hours(1))])

    assert count_iterations(pr, _BOTS) == 0


def test_comparison_uses_real_instants_across_a_dst_change() -> None:
    new_york = ZoneInfo("America/New_York")
    review_at = datetime(2024, 11, 3, 1, 45, tzinfo=new_york, fold=0)
    later_commit_at = datetime(2024, 11, 3, 1, 15, tzinfo=new_york, fold=1)
    pr = pull_request(
        reviews=[review("bob", review_at)],
        commits=[commit(later_commit_at)],
    )

    assert count_iterations(pr, _BOTS) == 1
