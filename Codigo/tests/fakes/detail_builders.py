"""Fábricas das linhas de detalhe de um PR (arquivos, reviews, comentários, commits)."""

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from revarq.domain.models.account import AccountKind
from revarq.domain.models.conversation_comment_record import ConversationCommentRecord
from revarq.domain.models.file_status import FileStatus
from revarq.domain.models.inline_comment_record import InlineCommentRecord
from revarq.domain.models.pull_request_commit_record import PullRequestCommitRecord
from revarq.domain.models.pull_request_file_record import PullRequestFileRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.review_record import ReviewRecord
from revarq.domain.models.review_state import ReviewState
from revarq.domain.models.sha import Sha

__all__ = [
    "AT",
    "commit_row",
    "conversation_row",
    "file_row",
    "inline_row",
    "review_row",
]

AT = datetime(2024, 1, 2, 3, 4, 5, tzinfo=UTC)


def repo(full_name: str) -> RepoId:
    return RepoId.from_full_name(full_name)


def file_row(
    pr_id: int = 1, path: str = "src/a.py", full_name: str = "o/r", **overrides: Any
) -> PullRequestFileRecord:
    default = PullRequestFileRecord(
        repo_id=repo(full_name),
        pr_id=pr_id,
        path=path,
        status=FileStatus.MODIFIED,
        previous_path=None,
        additions=3,
        deletions=1,
        is_production=True,
        module="core",
        exclusion_reason=None,
    )
    return replace(default, **overrides)


def review_row(
    pr_id: int = 1, review_id: str = "rv1", full_name: str = "o/r", **overrides: Any
) -> ReviewRecord:
    default = ReviewRecord(
        repo_id=repo(full_name),
        pr_id=pr_id,
        review_id=review_id,
        author_login="bob",
        author_kind=AccountKind.USER,
        author_association="MEMBER",
        author_is_bot=False,
        author_is_pr_author=False,
        state=ReviewState.APPROVED,
        body="looks good",
        submitted_at=AT,
        commit_sha=Sha("a" * 40),
    )
    return replace(default, **overrides)


def inline_row(
    pr_id: int = 1, comment_id: str = "c1", full_name: str = "o/r", **overrides: Any
) -> InlineCommentRecord:
    default = InlineCommentRecord(
        repo_id=repo(full_name),
        pr_id=pr_id,
        comment_id=comment_id,
        review_id="rv1",
        thread_id="t1",
        author_login="bob",
        author_kind=AccountKind.USER,
        author_association="MEMBER",
        author_is_bot=False,
        author_is_pr_author=False,
        body="rename this",
        path="src/a.py",
        line=10,
        created_at=AT,
        in_reply_to=None,
        outdated=False,
        resolved=False,
        resolved_by=None,
    )
    return replace(default, **overrides)


def conversation_row(
    pr_id: int = 1, comment_id: str = "i1", full_name: str = "o/r", **overrides: Any
) -> ConversationCommentRecord:
    default = ConversationCommentRecord(
        repo_id=repo(full_name),
        pr_id=pr_id,
        comment_id=comment_id,
        author_login="bob",
        author_kind=AccountKind.USER,
        author_association=None,
        author_is_bot=False,
        author_is_pr_author=False,
        body="thanks",
        created_at=AT,
    )
    return replace(default, **overrides)


def commit_row(
    pr_id: int = 1, char: str = "c", position: int = 1, full_name: str = "o/r", **overrides: Any
) -> PullRequestCommitRecord:
    default = PullRequestCommitRecord(
        repo_id=repo(full_name),
        pr_id=pr_id,
        sha=Sha(char * 40),
        position=position,
        committed_at=AT,
        author_login="alice",
    )
    return replace(default, **overrides)
