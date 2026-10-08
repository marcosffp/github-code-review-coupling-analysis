from dataclasses import replace

from revarq.domain.validation.child_rows_have_pull_request import ChildRowsHavePullRequest
from revarq.domain.validation.comment_count_matches_rows import CommentCountMatchesRows
from revarq.domain.validation.file_count_matches_rows import FileCountMatchesRows
from revarq.domain.validation.truncation_is_marked import TruncationIsMarked
from tests.fakes.contract_builders import dataset, pull_request_record
from tests.fakes.detail_builders import (
    commit_row,
    conversation_row,
    file_row,
    inline_row,
    review_row,
)


def _keys(violations: list) -> list[tuple[str, str]]:  # type: ignore[type-arg]
    return [(v.file, v.key) for v in violations]


def test_child_rows_whose_pull_request_is_stored_are_valid() -> None:
    data = dataset(
        pull_requests=(pull_request_record(1),),
        files=(file_row(1),),
        reviews=(review_row(1),),
        inline_comments=(inline_row(1),),
        conversation_comments=(conversation_row(1),),
        commits=(commit_row(1),),
    )

    assert ChildRowsHavePullRequest().check(data) == []


def test_each_orphan_table_is_reported_once_per_pull_request() -> None:
    data = dataset(
        pull_requests=(pull_request_record(1),),
        files=(file_row(2, "a.py"), file_row(2, "b.py")),
        reviews=(review_row(3),),
        inline_comments=(inline_row(1, full_name="x/y"),),
        conversation_comments=(conversation_row(4),),
        commits=(commit_row(5),),
    )

    violations = ChildRowsHavePullRequest().check(data)

    assert _keys(violations) == [
        ("pr_arquivos.csv", "o__r#2"),
        ("reviews.csv", "o__r#3"),
        ("comentarios_inline.csv", "x__y#1"),
        ("comentarios_conversa.csv", "o__r#4"),
        ("commits_pr.csv", "o__r#5"),
    ]
    assert {v.rule for v in violations} == {ChildRowsHavePullRequest.code}
    assert "2 row(s)" in violations[0].message


def test_the_comment_count_is_the_number_of_human_non_author_comment_rows() -> None:
    record = pull_request_record(1, comment_count=3)
    data = dataset(
        pull_requests=(record,),
        inline_comments=(
            inline_row(1, "a"),
            inline_row(1, "b", author_is_bot=True),
            inline_row(1, "c", author_is_pr_author=True),
        ),
        conversation_comments=(
            conversation_row(1, "d"),
            conversation_row(1, "e", author_login="ghost"),
            conversation_row(1, "f"),
        ),
    )

    assert CommentCountMatchesRows().check(data) == []


def test_a_mismatching_comment_count_is_reported() -> None:
    data = dataset(
        pull_requests=(pull_request_record(1, comment_count=2), pull_request_record(2)),
        inline_comments=(inline_row(1, "a"), inline_row(2, "z")),
    )

    violations = CommentCountMatchesRows().check(data)

    assert _keys(violations) == [("pr_dados.csv", "o__r#1")]
    assert violations[0].message == "n_comentarios is 2 but 1 comment row(s) count"


def test_a_pull_request_without_comments_and_with_zero_count_is_valid() -> None:
    data = dataset(pull_requests=(pull_request_record(1, comment_count=0),))

    assert CommentCountMatchesRows().check(data) == []


def test_the_changed_file_count_is_the_number_of_file_rows() -> None:
    data = dataset(
        pull_requests=(
            pull_request_record(1, changed_files=2, production_files=2, discussed_files=0),
            pull_request_record(2, changed_files=1, production_files=1, discussed_files=0),
        ),
        files=(file_row(1, "a.py"), file_row(1, "b.py"), file_row(2, "a.py"), file_row(2, "b.py")),
    )

    violations = FileCountMatchesRows().check(data)

    assert _keys(violations) == [("pr_dados.csv", "o__r#2")]
    assert violations[0].message == "arquivos_alterados is 1 but 2 file row(s) are stored"


def test_a_complete_pull_request_is_not_truncated() -> None:
    data = dataset(
        pull_requests=(pull_request_record(1, total_changed_files=2, commit_count=2),),
        files=(file_row(1, "a.py"), file_row(1, "b.py")),
        commits=(commit_row(1, "a"), commit_row(1, "b", 2)),
    )

    assert TruncationIsMarked().check(data) == []


def test_missing_counts_cannot_prove_a_truncation() -> None:
    record = pull_request_record(1, total_changed_files=None, commit_count=None)

    assert TruncationIsMarked().check(dataset(pull_requests=(record,))) == []


def test_missing_files_or_commits_without_the_mark_are_reported() -> None:
    data = dataset(
        pull_requests=(
            pull_request_record(1, total_changed_files=5, commit_count=1),
            pull_request_record(2, total_changed_files=1, commit_count=4),
        ),
        files=(file_row(1, "a.py"), file_row(2, "a.py")),
        commits=(commit_row(1, "a"), commit_row(2, "a")),
    )

    violations = TruncationIsMarked().check(data)

    assert _keys(violations) == [("pr_dados.csv", "o__r#1"), ("pr_dados.csv", "o__r#2")]
    assert "5" in violations[0].message
    assert "commits" in violations[1].message


def test_a_marked_truncation_is_accepted() -> None:
    record = pull_request_record(1, total_changed_files=500, commit_count=900, truncated=True)

    assert TruncationIsMarked().check(dataset(pull_requests=(record,))) == []


def test_rule_codes() -> None:
    assert ChildRowsHavePullRequest.code == "child_row_without_pull_request"
    assert CommentCountMatchesRows.code == "comment_count_matches_rows"
    assert FileCountMatchesRows.code == "file_count_matches_rows"
    assert TruncationIsMarked.code == "truncated_pull_request_unmarked"
    assert replace(dataset(), files=()).files == ()
