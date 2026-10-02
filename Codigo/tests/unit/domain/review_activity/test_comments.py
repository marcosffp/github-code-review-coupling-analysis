from datetime import UTC, datetime

from revarq.domain.review_activity.comments import count_comments
from revarq.domain.rules.bot_detector import BotDetector
from tests.fakes.builders import (
    conversation_comment,
    pull_request,
    review,
    review_comment,
)

_AT = datetime(2024, 1, 2, tzinfo=UTC)
_BOTS = BotDetector()


def test_one_of_each_kind_gives_three() -> None:
    pr = pull_request(
        reviews=[review("bob", _AT, body="looks good")],
        review_comments=[review_comment("bob", "a.py", _AT)],
        conversation_comments=[conversation_comment("carol", _AT)],
    )

    assert count_comments(pr, _BOTS) == 3


def test_pull_request_without_activity_has_no_comments() -> None:
    assert count_comments(pull_request(), _BOTS) == 0


def test_review_without_text_does_not_count() -> None:
    pr = pull_request(reviews=[review("bob", _AT), review("carol", _AT, body="   ")])

    assert count_comments(pr, _BOTS) == 0


def test_bot_comments_do_not_count() -> None:
    pr = pull_request(
        reviews=[review("dependabot[bot]", _AT, body="hi")],
        review_comments=[review_comment("ci[bot]", "a.py", _AT)],
        conversation_comments=[conversation_comment("codecov[bot]", _AT)],
    )

    assert count_comments(pr, _BOTS) == 0


def test_author_comments_count() -> None:
    pr = pull_request(
        review_comments=[review_comment("alice", "a.py", _AT)],
        conversation_comments=[conversation_comment("alice", _AT)],
    )

    assert count_comments(pr, _BOTS) == 2


def test_ghost_comments_count() -> None:
    pr = pull_request(
        reviews=[review(None, _AT, body="hi")],
        review_comments=[review_comment(None, "a.py", _AT)],
        conversation_comments=[conversation_comment(None, _AT)],
    )

    assert count_comments(pr, _BOTS) == 3


def test_every_comment_is_counted_even_from_same_person() -> None:
    pr = pull_request(
        review_comments=[review_comment("bob", "a.py", _AT), review_comment("bob", "a.py", _AT)]
    )

    assert count_comments(pr, _BOTS) == 2
