from datetime import UTC, date, datetime, timedelta

from revarq.application.selection.funnel_measurement import measure_funnel
from revarq.domain.models.commit_counts import CommitCounts
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.sha import Sha
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from tests.fakes.builders import (
    account,
    conversation_comment,
    pull_request,
    review,
    review_comment,
)

_GRID = FixedWindowGrid(date(2024, 3, 31), 30, 4)
_BOTS = BotDetector()
_AI = AiAgentDetector()
_COMMITS = CommitCounts(100, 10)
_PARENT = Sha("b" * 40)
_OTHER_PARENT = Sha("c" * 40)


def _in_window(window: int) -> datetime:
    return _GRID.snapshot_moment(window) - timedelta(days=1)


def _pr(number: int, window: int, **overrides: object) -> PullRequest:
    merged = _in_window(window)
    return pull_request(
        number=number,
        created_at=merged - timedelta(days=1),
        merged_at=merged,
        **overrides,
    )


def _reviewed(number: int, window: int, **overrides: object) -> PullRequest:
    at = _in_window(window)
    return _pr(number, window, reviews=(review("bob", at),), **overrides)


def test_counts_authors_reviews_and_bots() -> None:
    prs = [
        _reviewed(1, 1),
        _pr(2, 1),
        _pr(3, 2, author=account("dependabot[bot]", bot=True)),
        _pr(4, 2, author=account("copilot-swe-agent")),
        _reviewed(5, 3),
    ]

    m = measure_funnel(prs, _GRID, _BOTS, _AI, _COMMITS, 2)

    assert (m.merged_prs, m.human_authored_prs, m.human_reviewed_prs, m.bot_prs) == (5, 3, 2, 2)
    assert (m.commits_total, m.commits_without_pr) == (100, 10)


def test_self_review_and_bot_review_do_not_count() -> None:
    at = _in_window(1)
    prs = [
        _pr(1, 1, reviews=(review("alice", at),)),  # o próprio autor
        _pr(2, 1, reviews=(review("ci[bot]", at),)),
        _pr(3, 1, conversation_comments=(conversation_comment("bob", at),)),
    ]

    m = measure_funnel(prs, _GRID, _BOTS, _AI, _COMMITS, 2)

    assert m.human_reviewed_prs == 1


def test_inline_comments_are_counted_among_reviewed_prs_only() -> None:
    at = _in_window(1)
    prs = [
        _pr(1, 1, review_comments=(review_comment("bob", "a.py", at),)),
        _reviewed(2, 1),
        _pr(3, 1, review_comments=(review_comment("alice", "a.py", at),)),
    ]

    m = measure_funnel(prs, _GRID, _BOTS, _AI, _COMMITS, 2)

    assert (m.human_reviewed_prs, m.inline_commented_prs) == (2, 1)


def test_merge_methods_are_inferred_and_the_rest_is_unknown() -> None:
    prs = [
        _pr(1, 1, parent_sha=_PARENT, parent_shas=(_PARENT, _OTHER_PARENT)),
        _pr(2, 1, parent_sha=_PARENT, parent_shas=(_PARENT,), merge_commit_subject="fix (#2)"),
        _pr(3, 1, parent_sha=_PARENT, parent_shas=(_PARENT,), merge_commit_subject="fix"),
        _pr(4, 1),
    ]

    m = measure_funnel(prs, _GRID, _BOTS, _AI, _COMMITS, 2)

    assert (m.merge_count, m.squash_count, m.unknown_count) == (1, 1, 2)
    assert m.conforming_merge_ratio == 0.5


def test_reviewed_per_window_gives_median_and_low_windows() -> None:
    prs = [_reviewed(1, 1), _reviewed(2, 1), _reviewed(3, 1), _reviewed(4, 2), _reviewed(5, 2)]

    m = measure_funnel(prs, _GRID, _BOTS, _AI, _COMMITS, 3)

    # janelas 1..4 com 3, 2, 0 e 0 PRs revisados
    assert m.median_reviewed_per_window == 1.0
    assert m.low_windows == 3
    assert m.window_count == 4


def test_prs_outside_the_grid_are_ignored() -> None:
    outside = pull_request(
        number=9,
        created_at=datetime(2020, 1, 1, tzinfo=UTC),
        merged_at=datetime(2020, 1, 2, tzinfo=UTC),
    )

    m = measure_funnel([outside], _GRID, _BOTS, _AI, _COMMITS, 2)

    assert m.merged_prs == 0
    assert m.human_review_ratio == 0.0
