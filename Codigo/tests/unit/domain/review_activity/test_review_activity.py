from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.review_activity.review_activity import ReviewActivity, measure_review_activity
from revarq.domain.rules.bot_detector import BotDetector
from tests.fakes.builders import (
    changed_file,
    commit,
    conversation_comment,
    pull_request,
    review,
    review_comment,
)

_CREATED = datetime(2024, 1, 1, tzinfo=UTC)
_REVIEW_AT = _CREATED + timedelta(hours=10)


def _busy_pull_request() -> PullRequest:
    return pull_request(
        created_at=_CREATED,
        merged_at=_CREATED + timedelta(hours=48),
        files=[changed_file("a.py", 10, 2), changed_file("b.py", 3, 5), changed_file("c.py", 1, 1)],
        reviews=[review("bob", _REVIEW_AT, body="please change"), review("ci[bot]", _REVIEW_AT)],
        review_comments=[
            review_comment("bob", "a.py", _REVIEW_AT),
            review_comment("carol", "a.py", _REVIEW_AT),
            review_comment("carol", "b.py", _REVIEW_AT),
        ],
        conversation_comments=[conversation_comment("dave", _REVIEW_AT)],
        commits=[commit(_CREATED), commit(_REVIEW_AT + timedelta(hours=1))],
    )


def test_measures_every_field() -> None:
    pr = _busy_pull_request()

    assert measure_review_activity(pr, BotDetector()) == ReviewActivity(
        reviewer_count=2,
        comment_count=5,
        iteration_count=1,
        merge_time_hours=48.0,
        changed_files=3,
        discussed_files=2,
        changed_lines=22,
    )


def test_unmerged_pull_request_is_rejected() -> None:
    with pytest.raises(ContractViolation, match="not merged"):
        measure_review_activity(pull_request(merged_at=None), BotDetector())


def test_duplicate_file_paths_are_rejected() -> None:
    pr = pull_request(files=[changed_file("a.py"), changed_file("a.py")])

    with pytest.raises(ContractViolation, match="duplicate file path"):
        measure_review_activity(pr, BotDetector())


def _measured() -> ReviewActivity:
    return measure_review_activity(_busy_pull_request(), BotDetector())


def test_negative_value_is_rejected() -> None:
    with pytest.raises(ContractViolation, match="comment_count"):
        replace(_measured(), comment_count=-1)


def test_non_finite_merge_time_is_rejected() -> None:
    with pytest.raises(ContractViolation, match="merge_time_hours"):
        replace(_measured(), merge_time_hours=float("inf"))


def test_discussed_files_cannot_exceed_changed_files() -> None:
    with pytest.raises(ContractViolation, match="discussed_files"):
        replace(_measured(), changed_files=1, discussed_files=2)
