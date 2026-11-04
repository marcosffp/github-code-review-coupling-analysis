from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.review import Review
from revarq.domain.models.review_state import ReviewState
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.study.calendar import STUDY_CALENDAR as CAL
from revarq.domain.study.repository_metrics import repository_metrics
from revarq.domain.study.reviews import ReviewSplit, is_human_author, split_reviews
from tests.fakes.builders import account, pull_request, review, review_comment

_BOTS = BotDetector()
_AI = AiAgentDetector()
_CREATED = datetime(2024, 1, 1, tzinfo=UTC)
_MERGED = _CREATED + timedelta(days=2)


def _pr(**changes: Any) -> PullRequest:
    return pull_request(created_at=_CREATED, merged_at=_MERGED, **changes)


def _at(hours: float) -> datetime:
    return _CREATED + timedelta(hours=hours)


def _split(pr: PullRequest) -> ReviewSplit:
    return split_reviews(pr, _BOTS, _AI, CAL.cutoff)


def test_approved_and_changes_requested_always_count() -> None:
    pr = _pr(
        reviews=(
            review("bob", _at(1), state=ReviewState.APPROVED),
            review("carol", _at(2), state=ReviewState.CHANGES_REQUESTED),
        )
    )

    assert len(_split(pr).valid) == 2


def test_a_commented_review_needs_a_body_or_an_inline_comment() -> None:
    empty = review("bob", _at(1), state=ReviewState.COMMENTED, id="r1")
    with_body = review("carol", _at(2), "looks risky", state=ReviewState.COMMENTED, id="r2")
    inline_only = review("dave", _at(3), state=ReviewState.COMMENTED, id="r3")
    pr = _pr(
        reviews=(empty, with_body, inline_only),
        review_comments=(review_comment("dave", "a.py", _at(3), "nit", review_id="r3"),),
    )

    assert [r.author.login for r in _split(pr).valid if r.author] == ["carol", "dave"]


def test_dismissed_self_bot_and_ghost_reviews_do_not_count() -> None:
    pr = _pr(
        author=account("alice"),
        reviews=(
            review("bob", _at(1), state=ReviewState.DISMISSED),
            review("alice", _at(2), state=ReviewState.APPROVED),  # auto-review
            review("ci[bot]", _at(3), state=ReviewState.APPROVED),
            review(None, _at(4), state=ReviewState.APPROVED),  # ghost
            review("copilot-swe-agent", _at(5), state=ReviewState.APPROVED),
        ),
    )

    assert _split(pr).valid == ()


def test_reviews_after_the_merge_are_kept_apart() -> None:
    pr = _pr(
        reviews=(
            review("bob", _at(1), state=ReviewState.APPROVED),
            review("carol", _at(24 * 5), state=ReviewState.APPROVED),
        )
    )

    split = _split(pr)

    assert len(split.valid) == 1
    assert len(split.post_merge) == 1


def test_a_review_at_or_after_the_cutoff_is_not_observable() -> None:
    merged = CAL.cutoff + timedelta(days=1)
    pr = pull_request(
        created_at=CAL.cutoff - timedelta(days=1),
        merged_at=merged,
        reviews=(review("bob", CAL.cutoff, state=ReviewState.APPROVED),),
    )

    assert _split(pr).valid == ()


def test_authors_who_are_bots_agents_or_ghost_are_not_human() -> None:
    assert is_human_author(_pr(), _BOTS, _AI)
    assert not is_human_author(_pr(author=account("dependabot[bot]", bot=True)), _BOTS, _AI)
    assert not is_human_author(_pr(author=account("copilot-swe-agent")), _BOTS, _AI)
    assert not is_human_author(_pr(author=None), _BOTS, _AI)
    assert not is_human_author(_pr(author=account("ghost")), _BOTS, _AI)


def _approved(login: str, hours: float) -> Review:
    return review(login, _at(hours), state=ReviewState.APPROVED)


def test_repository_metrics_follow_the_definitions() -> None:
    prs = [
        _pr(number=1, reviews=(_approved("bob", 2), _approved("carol", 5))),
        _pr(number=2, reviews=(_approved("bob", 4),)),
        _pr(number=3),  # humano sem review
        _pr(number=4, author=account("ci[bot]", bot=True), reviews=(_approved("bob", 1),)),
    ]

    metrics = repository_metrics(prs, _BOTS, _AI, CAL)

    assert (metrics.human_prs, metrics.reviewed_prs) == (3, 2)
    assert metrics.dr == pytest.approx(2 / 3)  # o PR do bot não entra
    assert metrics.ti_hours == pytest.approx(3.0)  # mediana de 2 h e 4 h
    assert metrics.ar == pytest.approx(1.5)  # 3 reviews válidos em 2 PRs revisados
    assert metrics.nr == 2


def test_a_zero_denominator_is_na_never_zero() -> None:
    nothing = repository_metrics([], _BOTS, _AI, CAL)
    unreviewed = repository_metrics([_pr()], _BOTS, _AI, CAL)

    assert (nothing.dr, nothing.ti_hours, nothing.ar) == (None, None, None)
    assert unreviewed.dr == 0.0
    assert unreviewed.ti_hours is None
    assert unreviewed.ar is None
    assert unreviewed.nr == 0


def test_prs_outside_the_period_or_merged_after_the_cutoff_are_ignored() -> None:
    before = pull_request(created_at=datetime(2023, 6, 1, tzinfo=UTC),
                          merged_at=datetime(2023, 6, 30, 23, 59, tzinfo=UTC))  # fmt: skip
    after = pull_request(created_at=CAL.cutoff - timedelta(days=1), merged_at=CAL.cutoff)
    inside = pull_request(created_at=CAL.cutoff - timedelta(days=2),
                          merged_at=CAL.cutoff - timedelta(minutes=1))  # fmt: skip

    metrics = repository_metrics([before, after, inside], _BOTS, _AI, CAL)

    assert metrics.human_prs == 1
