from datetime import UTC, datetime

from revarq.domain.review_activity.reviewers import count_human_reviewers, human_reviewer_logins
from revarq.domain.rules.bot_detector import BotDetector
from tests.fakes.builders import (
    conversation_comment,
    pull_request,
    review,
    review_comment,
)

_AT = datetime(2024, 1, 2, tzinfo=UTC)
_BOTS = BotDetector()


def test_review_and_inline_comment_of_same_person_count_once() -> None:
    pr = pull_request(
        reviews=[review("bob", _AT)],
        review_comments=[review_comment("bob", "a.py", _AT)],
    )

    assert count_human_reviewers(pr, _BOTS) == 1
    assert human_reviewer_logins(pr, _BOTS) == frozenset({"bob"})


def test_distinct_people_are_counted() -> None:
    pr = pull_request(
        reviews=[review("bob", _AT)],
        review_comments=[review_comment("carol", "a.py", _AT)],
    )

    assert count_human_reviewers(pr, _BOTS) == 2


def test_logins_differing_only_in_case_count_once() -> None:
    pr = pull_request(reviews=[review("Bob", _AT), review("bob", _AT)])

    assert count_human_reviewers(pr, _BOTS) == 1


def test_author_is_excluded() -> None:
    pr = pull_request(reviews=[review("alice", _AT)])

    assert count_human_reviewers(pr, _BOTS) == 0


def test_author_exclusion_ignores_case() -> None:
    pr = pull_request(reviews=[review("ALICE", _AT)])

    assert count_human_reviewers(pr, _BOTS) == 0


def test_bot_is_excluded() -> None:
    pr = pull_request(
        reviews=[review("dependabot[bot]", _AT)],
        review_comments=[review_comment("copilot[bot]", "a.py", _AT)],
    )

    assert count_human_reviewers(pr, _BOTS) == 0


def test_ghost_is_excluded() -> None:
    pr = pull_request(
        reviews=[review(None, _AT)],
        review_comments=[review_comment(None, "a.py", _AT)],
    )

    assert count_human_reviewers(pr, _BOTS) == 0


def test_conversation_comment_does_not_count() -> None:
    pr = pull_request(conversation_comments=[conversation_comment("bob", _AT)])

    assert count_human_reviewers(pr, _BOTS) == 0


def test_ghost_author_does_not_exclude_anyone() -> None:
    pr = pull_request(author=None, reviews=[review("bob", _AT)])

    assert count_human_reviewers(pr, _BOTS) == 1
