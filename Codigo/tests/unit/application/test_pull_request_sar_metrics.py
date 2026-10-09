from datetime import timedelta
from typing import Any

import pytest

from revarq.application.pull_request_sar_metrics import main_population, pull_request_sar_metrics
from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.review_state import ReviewState
from tests.fakes.contract_builders import pull_request_record, release_date, repo
from tests.fakes.detail_builders import conversation_row, inline_row, review_row

_LANGUAGES = {repo("o/r"): Language.PYTHON}


def _pr(pr_id: int, **overrides: Any) -> PullRequestRecord:
    return pull_request_record(pr_id, **{"fixed_window": 1, **overrides})


def _three() -> list[PullRequestRecord]:
    return [
        _pr(
            1,
            reviewer_count=0,
            comment_count=0,
            discussed_files=0,
            had_human_review=False,
            iteration_count=0,
        ),
        _pr(2, reviewer_count=1, comment_count=2, discussed_files=1),
        _pr(3, reviewer_count=3, comment_count=6, discussed_files=2, iteration_count=4),
    ]


def test_population_needs_a_fixed_window_and_a_production_file() -> None:
    prs = [
        pull_request_record(1),
        _pr(2),
        _pr(3, production_files=0, discussed_files=0),
        _pr(4, author_is_bot=True),
    ]

    assert [pr.pr_id for pr in main_population(prs)] == [2, 4]


def test_a_pull_request_with_no_review_is_in_the_population_with_zero_components() -> None:
    rows = pull_request_sar_metrics(_three(), [], [], [], _LANGUAGES)

    first = rows[0]
    assert (first.reviewer_count, first.relative_coverage, first.review_density) == (0, 0.0, 0.0)
    assert first.had_human_review is False
    assert first.review_activity_score < rows[1].review_activity_score
    assert rows[1].review_activity_score < rows[2].review_activity_score


def test_the_three_indices_are_fitted_on_the_whole_population() -> None:
    rows = pull_request_sar_metrics(_three(), [], [], [], _LANGUAGES)

    # PR 3 é o máximo em todas as colunas; PR 1 o mínimo
    assert rows[2].review_activity_score == 1.0
    assert rows[2].sar_minmax == pytest.approx(1.0)
    assert rows[0].sar_minmax == 0.0
    assert rows[0].sar_winsor == 0.0
    assert 0.0 < rows[1].sar_minmax < 1.0
    assert 0.0 < rows[1].sar_winsor < 1.0


def test_the_rank_sar_differs_from_min_max_on_heavy_tails() -> None:
    prs = [_pr(i, comment_count=c, discussed_files=1) for i, c in enumerate([0, 1, 2, 3, 1000], 1)]

    rows = pull_request_sar_metrics(prs, [], [], [], _LANGUAGES)

    assert rows[3].sar_minmax < 0.1
    assert rows[3].review_density == pytest.approx(1.5)


def test_review_components_come_from_the_child_tables() -> None:
    prs = [_pr(1, first_review_at=release_date(0) + timedelta(days=2))]
    reviews = [
        review_row(1, "a", state=ReviewState.APPROVED),
        review_row(1, "b", state=ReviewState.APPROVED, author_is_pr_author=True),
        review_row(1, "c", state=ReviewState.CHANGES_REQUESTED),
        review_row(1, "d", state=ReviewState.APPROVED, author_is_bot=True),
        review_row(1, "e", state=ReviewState.COMMENTED),
    ]
    inline = [inline_row(1, "i1"), inline_row(1, "i2", author_is_pr_author=True)]
    conversation = [
        conversation_row(1, "c1"),
        conversation_row(1, "c2", author_is_pr_author=True),
        conversation_row(1, "c3", author_is_bot=True),
        conversation_row(1, "c4"),
    ]

    (row,) = pull_request_sar_metrics(prs, reviews, inline, conversation, _LANGUAGES)

    assert row.approval_count == 1
    assert row.changes_requested_count == 1
    assert row.conversation_comment_count == 2
    # comentários de não-bots: 2 inline + 3 de conversa; do autor: 2 de 5
    assert row.author_comment_share == pytest.approx(2 / 5)
    # pronto em D0, primeira revisão em D2
    assert row.hours_to_first_review == pytest.approx(48.0)


def test_no_comments_and_no_first_review_leave_the_optional_columns_empty() -> None:
    (row,) = pull_request_sar_metrics([_pr(1, first_review_at=None)], [], [], [], _LANGUAGES)

    assert row.author_comment_share is None
    assert row.hours_to_first_review is None


def test_the_columns_are_copied_from_the_pull_request_and_the_language() -> None:
    prs = [_pr(1, large=True, author_is_ai_agent=True, creates_or_removes_module=True)]

    (row,) = pull_request_sar_metrics(prs, [], [], [], _LANGUAGES)

    assert (row.language, row.fixed_window, row.large) == (Language.PYTHON, 1, True)
    assert (row.author_is_ai_agent, row.creates_or_removes_module) == (True, True)
    assert (row.changed_files, row.changed_lines, row.touched_module_count) == (2, 10, 1)


def test_the_result_is_deterministic_and_sorted() -> None:
    prs = list(reversed(_three()))

    first = pull_request_sar_metrics(prs, [], [], [], _LANGUAGES)

    assert first == pull_request_sar_metrics(_three(), [], [], [], _LANGUAGES)
    assert [row.pr_id for row in first] == [1, 2, 3]


def test_empty_population_gives_no_rows_and_a_missing_language_is_an_error() -> None:
    assert pull_request_sar_metrics([pull_request_record(1)], [], [], [], _LANGUAGES) == ()
    with pytest.raises(ContractViolation, match="language"):
        pull_request_sar_metrics([_pr(1)], [], [], [], {})
