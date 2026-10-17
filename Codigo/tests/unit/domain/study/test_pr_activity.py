from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from revarq.domain.models.changed_file import ChangedFile
from revarq.domain.models.file_status import FileStatus
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.review_state import ReviewState
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.study.calendar import STUDY_CALENDAR as CAL
from revarq.domain.study.pr_activity import PrActivity, pr_activity
from tests.fakes.builders import (
    account,
    changed_file,
    commit,
    conversation_comment,
    pull_request,
    review,
    review_comment,
)

_CREATED = datetime(2024, 1, 1, tzinfo=UTC)
_MERGED = _CREATED + timedelta(days=4)
_PROD = ("a.py", "b.py", "c.py", "d.py")


def _at(hours: float) -> datetime:
    return _CREATED + timedelta(hours=hours)


def _pr(**changes: Any) -> PullRequest:
    files = tuple(changed_file(path) for path in (*_PROD, "tests/test_a.py"))
    base: dict[str, Any] = {"created_at": _CREATED, "merged_at": _MERGED, "files": files}
    return pull_request(**{**base, **changes})


def _activity(pr: PullRequest, paths: tuple[str, ...] = _PROD) -> PrActivity:
    result = pr_activity(pr, paths, BotDetector(), AiAgentDetector(), CAL.cutoff)
    assert result is not None
    return result


def test_the_four_factors_of_a_reviewed_pr_are_computed_by_hand() -> None:
    pr = _pr(
        author=account("alice"),
        reviews=(
            review(
                "bob", _at(10), "please split this", state=ReviewState.CHANGES_REQUESTED, id="r1"
            ),
            review("carol", _at(20), state=ReviewState.APPROVED),
        ),
        review_comments=(
            review_comment("bob", "a.py", _at(10), "why?", review_id="r1"),
            review_comment("bob", "a.py", _at(11), "and here"),
            review_comment("bob", "b.py", _at(12), "nit"),
            review_comment("alice", "c.py", _at(13), "done"),  # autor: não conta
        ),
        conversation_comments=(
            conversation_comment("carol", _at(14), "lgtm"),
            conversation_comment("ci[bot]", _at(15), "coverage"),  # bot: não conta
        ),
        commits=(commit(_at(5)), commit(_at(30), "d"), commit(_at(40), "e")),
    )

    result = _activity(pr)

    # comentários: 3 inline + 1 conversa + 1 corpo de review (bob) = 5, em 4 arquivos de produção
    assert result.comments_per_file == pytest.approx(5 / 4)
    # 2 commits depois do primeiro review (h10), em 4 dias abertos
    assert result.iteration_rate == pytest.approx(2 / 4)
    # a.py e b.py têm comentário inline humano: 2 de 4
    assert result.coverage == pytest.approx(2 / 4)
    assert result.reviewers == 2
    assert (result.valid_reviews, result.reviewed) == (2, True)
    assert result.production_files == 4


def test_a_pr_without_any_valid_review_keeps_zero_iterations_coverage_and_reviewers() -> None:
    pr = _pr(
        reviews=(review("bob", _at(5), state=ReviewState.DISMISSED),),
        commits=(commit(_at(30)),),
        conversation_comments=(conversation_comment("bob", _at(6), "hm"),),
    )

    result = _activity(pr)

    assert (result.iteration_rate, result.coverage, result.reviewers) == (0.0, 0.0, 0)
    assert result.comments_per_file == pytest.approx(1 / 4)
    assert result.reviewed is False


def test_open_days_never_go_below_one() -> None:
    pr = _pr(
        merged_at=_CREATED + timedelta(hours=6),
        reviews=(review("bob", _at(1), state=ReviewState.APPROVED),),
        commits=(commit(_at(2)), commit(_at(3), "d")),
    )

    assert _activity(pr).iteration_rate == pytest.approx(2 / 1)


def test_comments_after_the_merge_or_the_cutoff_do_not_count() -> None:
    pr = _pr(
        reviews=(review("bob", _at(1), state=ReviewState.APPROVED),),
        review_comments=(review_comment("bob", "a.py", _MERGED + timedelta(hours=1), "late"),),
        conversation_comments=(
            conversation_comment("bob", _MERGED + timedelta(minutes=1), "late too"),
            conversation_comment("bob", CAL.cutoff + timedelta(days=1), "after the cutoff"),
        ),
    )

    result = _activity(pr)

    assert (result.comments_per_file, result.coverage) == (0.0, 0.0)


def test_a_comment_on_the_old_path_of_a_renamed_file_covers_the_new_path() -> None:
    pr = _pr(
        files=(
            ChangedFile(
                "new_name.py", 1, 0, status=FileStatus.RENAMED, previous_path="old_name.py"
            ),
            changed_file("b.py"),
        ),
        reviews=(review("bob", _at(1), state=ReviewState.APPROVED),),
        review_comments=(review_comment("bob", "old_name.py", _at(2), "x"),),
    )

    assert _activity(pr, ("new_name.py", "b.py")).coverage == pytest.approx(1 / 2)


def test_only_production_files_are_the_denominator() -> None:
    pr = _pr(
        reviews=(review("bob", _at(1), "x", state=ReviewState.COMMENTED),),
        review_comments=(review_comment("bob", "tests/test_a.py", _at(2), "in a test"),),
    )

    result = _activity(pr, ("a.py", "b.py"))

    assert result.production_files == 2
    assert result.coverage == 0.0  # o comentário foi em arquivo de teste
    assert result.comments_per_file == pytest.approx(2 / 2)  # corpo do review + inline


def test_a_pr_without_production_files_or_not_merged_is_outside_the_population() -> None:
    assert pr_activity(_pr(), (), BotDetector(), AiAgentDetector(), CAL.cutoff) is None
    open_pr = _pr(merged_at=None)
    assert pr_activity(open_pr, _PROD, BotDetector(), AiAgentDetector(), CAL.cutoff) is None


def test_reviewers_are_distinct_logins_ignoring_case() -> None:
    pr = _pr(
        reviews=(
            review("Bob", _at(1), state=ReviewState.APPROVED),
            review("bob", _at(2), state=ReviewState.CHANGES_REQUESTED),
            review("copilot-swe-agent", _at(3), state=ReviewState.APPROVED),
        )
    )

    result = _activity(pr)

    assert (result.reviewers, result.valid_reviews) == (1, 2)
