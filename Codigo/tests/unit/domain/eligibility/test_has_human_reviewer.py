from datetime import UTC, datetime

from revarq.domain.eligibility.has_human_reviewer import HasHumanReviewer
from revarq.domain.rules.bot_detector import BotDetector
from tests.fakes.builders import conversation_comment, pull_request, review

_AT = datetime(2024, 1, 2, tzinfo=UTC)
_RULE = HasHumanReviewer(BotDetector())


def test_reason() -> None:
    assert _RULE.reason == "no_human_reviewer"


def test_accepts_one_human_reviewer() -> None:
    assert _RULE.accepts(pull_request(reviews=[review("bob", _AT)]))


def test_rejects_when_only_the_author_reviewed() -> None:
    assert not _RULE.accepts(pull_request(reviews=[review("alice", _AT)]))


def test_rejects_when_only_a_bot_reviewed() -> None:
    assert not _RULE.accepts(pull_request(reviews=[review("ci[bot]", _AT)]))


def test_rejects_pull_request_without_reviews() -> None:
    assert not _RULE.accepts(pull_request())


def test_conversation_comment_is_not_a_review() -> None:
    assert not _RULE.accepts(pull_request(conversation_comments=[conversation_comment("bob", _AT)]))
