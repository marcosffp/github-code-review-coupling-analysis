"""Campos ricos (ids, texto, estado, detalhes de merge) dos modelos do PR."""

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.account import Account
from revarq.domain.models.changed_file import ChangedFile
from revarq.domain.models.conversation_comment import ConversationComment
from revarq.domain.models.file_status import FileStatus
from revarq.domain.models.pull_request_commit import PullRequestCommit
from revarq.domain.models.review import Review
from revarq.domain.models.review_comment import ReviewComment
from revarq.domain.models.review_state import ReviewState
from revarq.domain.models.sha import Sha
from tests.fakes import builders

_AT = datetime(2024, 1, 2, tzinfo=UTC)


def test_review_defaults_and_round_trip() -> None:
    plain = Review(Account("bob"), _AT)
    assert (plain.id, plain.state, plain.commit_sha, plain.author_association) == (
        None,
        None,
        None,
        None,
    )

    rich = Review(
        Account("bob"),
        _AT,
        "ok",
        id="PRR_1",
        state=ReviewState.CHANGES_REQUESTED,
        commit_sha=Sha("a" * 40),
        author_association="MEMBER",
    )
    assert replace(rich) == rich
    assert rich.state is ReviewState.CHANGES_REQUESTED
    assert rich.commit_sha == Sha("a" * 40)


def test_review_rejects_blank_identifier_fields() -> None:
    for field in ("id", "author_association"):
        with pytest.raises(ContractViolation, match=field):
            Review(Account("bob"), _AT, **{field: " "})  # type: ignore[arg-type]


def test_review_state_values() -> None:
    assert [state.value for state in ReviewState] == [
        "APPROVED",
        "CHANGES_REQUESTED",
        "COMMENTED",
        "DISMISSED",
        "PENDING",
    ]


def test_review_comment_defaults() -> None:
    comment = ReviewComment(Account("bob"), "a.py", _AT)

    assert comment.body == ""
    assert comment.line is None
    assert comment.outdated is False
    assert comment.resolved is False
    assert comment.resolved_by is None
    for name in ("id", "thread_id", "review_id", "in_reply_to", "author_association"):
        assert getattr(comment, name) is None


def test_review_comment_round_trip() -> None:
    comment = ReviewComment(
        Account("bob"),
        "a.py",
        _AT,
        body="move this",
        id="C2",
        line=10,
        thread_id="T1",
        review_id="R1",
        in_reply_to="C1",
        outdated=True,
        resolved=True,
        resolved_by="alice",
        author_association="OWNER",
    )

    assert replace(comment) == comment
    assert comment.in_reply_to == "C1"
    assert comment.resolved_by == "alice"


def test_review_comment_rejects_bad_values() -> None:
    for kwargs in ({"line": 0}, {"id": ""}, {"thread_id": " "}, {"resolved_by": ""}):
        with pytest.raises(ContractViolation, match=next(iter(kwargs))):
            ReviewComment(Account("bob"), "a.py", _AT, **kwargs)


def test_review_comment_resolved_by_requires_resolved() -> None:
    with pytest.raises(ContractViolation, match="resolved_by"):
        ReviewComment(Account("bob"), "a.py", _AT, resolved_by="alice")


def test_conversation_comment_round_trip() -> None:
    comment = ConversationComment(
        Account("bob"), _AT, body="hi", id="IC_1", author_association="NONE"
    )

    assert replace(comment) == comment
    assert ConversationComment(None, _AT).body == ""
    assert ConversationComment(None, _AT).id is None


def test_conversation_comment_rejects_blank_id() -> None:
    with pytest.raises(ContractViolation, match="id"):
        ConversationComment(None, _AT, id=" ")


def test_commit_author_login() -> None:
    assert PullRequestCommit(Sha("c" * 40), _AT).author_login is None
    assert PullRequestCommit(Sha("c" * 40), _AT, author_login="bob").author_login == "bob"
    with pytest.raises(ContractViolation, match="author_login"):
        PullRequestCommit(Sha("c" * 40), _AT, author_login=" ")


def test_changed_file_status_and_previous_path() -> None:
    plain = ChangedFile("a.py", 1, 0)
    assert plain.status is None
    assert plain.previous_path is None

    renamed = ChangedFile("b.py", 0, 0, FileStatus.RENAMED, "a.py")
    assert renamed.previous_path == "a.py"
    assert [status.value for status in FileStatus] == [
        "added",
        "modified",
        "removed",
        "renamed",
        "copied",
        "changed",
    ]


def test_changed_file_previous_path_only_for_rename_or_copy() -> None:
    with pytest.raises(ContractViolation, match="previous_path"):
        ChangedFile("b.py", 0, 0, FileStatus.MODIFIED, "a.py")
    with pytest.raises(ContractViolation, match="previous_path"):
        ChangedFile("b.py", 0, 0, None, "a.py")
    with pytest.raises(ContractViolation, match="previous_path"):
        ChangedFile("b.py", 0, 0, FileStatus.RENAMED, " ")


def test_pull_request_defaults_keep_old_behaviour() -> None:
    pr = builders.pull_request()

    assert pr.id is None
    assert pr.merged_by is None
    assert pr.parent_shas == ()
    assert pr.merge_commit_subject is None
    assert (pr.additions, pr.deletions, pr.changed_files, pr.commit_count) == (None,) * 4
    assert pr.is_draft is False
    assert pr.ready_for_review_at is None
    assert pr.truncated is False
    assert pr.author_association is None


def test_pull_request_round_trip_and_hashable() -> None:
    pr = builders.pull_request(
        id="PR_1",
        merged_by="carol",
        parent_shas=[Sha("b" * 40), Sha("d" * 40)],
        merge_commit_subject="Fix x (#1)",
        additions=10,
        deletions=2,
        changed_files=3,
        commit_count=2,
        is_draft=True,
        ready_for_review_at=datetime(2024, 1, 2, tzinfo=UTC),
        truncated=True,
        author_association="MEMBER",
    )

    assert replace(pr) == pr
    assert isinstance(pr.parent_shas, tuple)
    assert isinstance(hash(pr), int)


def test_pull_request_first_parent_must_match_parent_sha() -> None:
    with pytest.raises(ContractViolation, match="parent_shas"):
        builders.pull_request(parent_shas=(Sha("e" * 40),))


@pytest.mark.parametrize("field", ["additions", "deletions", "changed_files", "commit_count"])
def test_pull_request_counts_must_not_be_negative(field: str) -> None:
    with pytest.raises(ContractViolation, match=field):
        builders.pull_request(**{field: -1})


@pytest.mark.parametrize("field", ["id", "merged_by", "merge_commit_subject", "author_association"])
def test_pull_request_text_fields_must_not_be_blank(field: str) -> None:
    with pytest.raises(ContractViolation, match=field):
        builders.pull_request(**{field: " "})


def test_pull_request_ready_for_review_must_be_aware() -> None:
    with pytest.raises(ContractViolation, match="ready_for_review_at"):
        builders.pull_request(ready_for_review_at=datetime(2024, 1, 2))  # noqa: DTZ001
