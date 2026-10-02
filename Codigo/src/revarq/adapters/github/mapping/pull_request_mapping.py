"""Mapeamento de um nó de PR do GraphQL para ``PullRequest``.

Erros de formato dão ``PermanentError``; invariantes do domínio violadas passam como
``ContractViolation`` (quem chama decide descartar o PR).
"""

from revarq.adapters.github.mapping.account_mapping import account_from_actor
from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.domain.errors import PermanentError
from revarq.domain.models.account import Account
from revarq.domain.models.changed_file import ChangedFile
from revarq.domain.models.conversation_comment import ConversationComment
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.pull_request_commit import PullRequestCommit
from revarq.domain.models.review import Review
from revarq.domain.models.review_comment import ReviewComment
from revarq.domain.models.sha import Sha

__all__ = ["pull_request_from_node"]


def pull_request_from_node(node: JsonReader) -> PullRequest:
    merge_sha, parent_sha = _merge_commit_shas(node)
    return PullRequest(
        number=node.integer("number"),
        title=node.string("title"),
        author=_author(node),
        created_at=node.datetime("createdAt"),
        merged_at=node.optional_datetime("mergedAt"),
        base_branch=node.string("baseRefName"),
        merge_commit_sha=merge_sha,
        parent_sha=parent_sha,
        labels=_labels(node),
        reviews=_reviews(node),
        review_comments=_review_comments(node),
        conversation_comments=_conversation_comments(node),
        commits=_commits(node),
        files=_files(node),
    )


def _nodes(node: JsonReader, connection: str) -> tuple[JsonReader, ...]:
    reader = node.optional_child(connection)
    if reader is None:
        raise PermanentError(f"{node.path}.{connection}: connection is null")
    return reader.children("nodes")


def _author(node: JsonReader) -> Account | None:
    return account_from_actor(node.optional_child("author"))


def _merge_commit_shas(node: JsonReader) -> tuple[Sha | None, Sha | None]:
    merge_commit = node.optional_child("mergeCommit")
    if merge_commit is None:
        return None, None
    parents = _nodes(merge_commit, "parents")
    parent_sha = Sha(parents[0].string("oid")) if parents else None
    return Sha(merge_commit.string("oid")), parent_sha


def _labels(node: JsonReader) -> tuple[str, ...]:
    return tuple(label.string("name") for label in _nodes(node, "labels"))


def _reviews(node: JsonReader) -> tuple[Review, ...]:
    submitted = [
        (review, submitted_at)
        for review in _nodes(node, "reviews")
        if (submitted_at := review.optional_datetime("submittedAt")) is not None
    ]
    return tuple(
        Review(author=_author(review), submitted_at=submitted_at, body=review.string("body"))
        for review, submitted_at in submitted
    )


def _review_comments(node: JsonReader) -> tuple[ReviewComment, ...]:
    return tuple(
        _review_comment(comment, thread.optional_string("path"))
        for thread in _nodes(node, "reviewThreads")
        for comment in _nodes(thread, "comments")
    )


def _review_comment(comment: JsonReader, thread_path: str | None) -> ReviewComment:
    path = thread_path if thread_path is not None else comment.string("path")
    return ReviewComment(
        author=_author(comment), path=path, created_at=comment.datetime("createdAt")
    )


def _conversation_comments(node: JsonReader) -> tuple[ConversationComment, ...]:
    return tuple(
        ConversationComment(author=_author(comment), created_at=comment.datetime("createdAt"))
        for comment in _nodes(node, "comments")
    )


def _commits(node: JsonReader) -> tuple[PullRequestCommit, ...]:
    commits = (item.child("commit") for item in _nodes(node, "commits"))
    return tuple(
        PullRequestCommit(
            sha=Sha(commit.string("oid")), committed_at=commit.datetime("committedDate")
        )
        for commit in commits
    )


def _files(node: JsonReader) -> tuple[ChangedFile, ...]:
    return tuple(
        ChangedFile(
            path=file.string("path"),
            additions=file.integer("additions"),
            deletions=file.integer("deletions"),
        )
        for file in _nodes(node, "files")
    )
