from datetime import UTC, datetime

import pytest

from revarq.domain.models.pull_request import PullRequest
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


def _pr_with(
    inline: list[str | None],
    conversation: list[str | None],
    body_reviewers: list[str] | None = None,
) -> PullRequest:
    """PR de autor ``alice`` com comentários dos logins dados."""
    return pull_request(
        reviews=[review(login, _AT, body="texto") for login in body_reviewers or []],
        review_comments=[review_comment(login, "a.py", _AT) for login in inline],
        conversation_comments=[conversation_comment(login, _AT) for login in conversation],
    )


@pytest.mark.parametrize(
    ("inline", "conversation", "expected"),
    [
        ([], [], 0),
        (["bob"], ["carol"], 2),
        (["bob", "bob"], [], 2),
        (["alice"], [], 0),
        ([], ["alice"], 0),
        (["alice", "alice"], ["alice"], 0),
        (["alice", "bob"], ["alice", "carol"], 2),
        (["ALICE"], ["Alice"], 0),
        (["dependabot[bot]"], ["codecov[bot]"], 0),
        ([None], [None], 0),
        (["bob", "ci[bot]", "alice", None], ["carol", "x[bot]", "alice"], 2),
    ],
)
def test_counts_only_human_comments_that_are_not_the_author(
    inline: list[str | None], conversation: list[str | None], expected: int
) -> None:
    assert count_comments(_pr_with(inline, conversation), _BOTS) == expected


def test_pull_request_without_activity_has_no_comments() -> None:
    assert count_comments(pull_request(), _BOTS) == 0


def test_review_text_is_not_a_comment() -> None:
    pr = _pr_with([], [], body_reviewers=["bob", "carol"])

    assert count_comments(pr, _BOTS) == 0


def test_pull_request_by_ghost_author_counts_other_humans_only() -> None:
    pr = pull_request(
        author=None,
        review_comments=[review_comment("bob", "a.py", _AT)],
        conversation_comments=[conversation_comment(None, _AT)],
    )

    assert count_comments(pr, _BOTS) == 1
