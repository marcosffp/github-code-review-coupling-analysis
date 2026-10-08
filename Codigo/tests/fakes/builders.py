"""Fábricas de objetos de domínio para os testes."""

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from revarq.domain.models.account import Account
from revarq.domain.models.changed_file import ChangedFile
from revarq.domain.models.conversation_comment import ConversationComment
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.pull_request_commit import PullRequestCommit
from revarq.domain.models.review import Review
from revarq.domain.models.review_comment import ReviewComment
from revarq.domain.models.sha import Sha

__all__ = [
    "account",
    "changed_file",
    "commit",
    "conversation_comment",
    "pull_request",
    "review",
    "review_comment",
]


def _author(login: str | None) -> Account | None:
    return None if login is None else account(login)


def account(login: str = "alice", bot: bool = False) -> Account:
    return Account(login, is_bot_type=bot)


def review(login: str | None, at: datetime, body: str = "", **details: Any) -> Review:
    return Review(_author(login), at, body, **details)


def review_comment(
    login: str | None, path: str, at: datetime, body: str = "", **details: Any
) -> ReviewComment:
    return ReviewComment(_author(login), path, at, body, **details)


def conversation_comment(
    login: str | None, at: datetime, body: str = "", **details: Any
) -> ConversationComment:
    return ConversationComment(_author(login), at, body, **details)


def commit(at: datetime, sha_char: str = "c", author_login: str | None = None) -> PullRequestCommit:
    return PullRequestCommit(Sha(sha_char * 40), at, author_login)


def changed_file(path: str, additions: int = 1, deletions: int = 0) -> ChangedFile:
    return ChangedFile(path, additions, deletions)


_DEFAULT_PULL_REQUEST = PullRequest(
    number=1,
    title="fix: x",
    author=account(),
    created_at=datetime(2024, 1, 1, tzinfo=UTC),
    merged_at=datetime(2024, 1, 3, tzinfo=UTC),
    base_branch="main",
    merge_commit_sha=Sha("a" * 40),
    parent_sha=Sha("b" * 40),
)


def pull_request(**overrides: Any) -> PullRequest:
    return replace(_DEFAULT_PULL_REQUEST, **overrides)
