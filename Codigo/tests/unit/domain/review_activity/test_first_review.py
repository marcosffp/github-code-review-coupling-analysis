from datetime import UTC, datetime, timedelta

from revarq.domain.review_activity.first_review import first_review_at
from revarq.domain.rules.bot_detector import BotDetector
from tests.fakes.builders import conversation_comment, pull_request, review, review_comment

_AT = datetime(2024, 1, 2, tzinfo=UTC)
_BOTS = BotDetector()


def _hours(offset: int) -> datetime:
    return _AT + timedelta(hours=offset)


def test_is_the_earliest_review_or_inline_comment_of_a_non_author() -> None:
    pr = pull_request(
        reviews=[review("bob", _hours(5))],
        review_comments=[review_comment("carol", "a.py", _hours(2))],
    )

    assert first_review_at(pr, _BOTS) == _hours(2)


def test_ignores_the_author_bots_ghosts_and_conversation_comments() -> None:
    pr = pull_request(
        reviews=[
            review("ALICE", _hours(1)),
            review("dependabot[bot]", _hours(2)),
            review(None, _hours(3)),
            review("bob", _hours(9)),
        ],
        review_comments=[review_comment("alice", "a.py", _hours(1))],
        conversation_comments=[conversation_comment("bob", _hours(0))],
    )

    assert first_review_at(pr, _BOTS) == _hours(9)


def test_is_missing_without_a_review_by_a_non_author() -> None:
    pr = pull_request(
        reviews=[review("alice", _hours(1))],
        conversation_comments=[conversation_comment("bob", _hours(0))],
    )

    assert first_review_at(pr, _BOTS) is None
