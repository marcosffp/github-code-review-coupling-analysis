"""Mapeamento de um nó de PR do GraphQL para ``PullRequest``.

Erros de formato dão ``PermanentError``; invariantes do domínio violadas passam como
``ContractViolation`` (quem chama decide descartar o PR).

Os campos ricos (texto, ids, estado, detalhes de merge) são lidos de forma tolerante: se a
chave não veio no nó, o campo fica no padrão do domínio. A consulta sempre os pede, e um
teste confere que a seleção cobre tudo o que o mapeador lê.
"""

from datetime import datetime

from revarq.adapters.github.mapping.account_mapping import account_from_actor
from revarq.adapters.github.mapping.details_mapping import (
    optional_integer,
    optional_login,
    optional_text,
    ready_for_review_at,
    require_enum,
    thread_comment_nodes,
    truncated,
)
from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.domain.errors import PermanentError
from revarq.domain.models.account import Account
from revarq.domain.models.changed_file import ChangedFile
from revarq.domain.models.conversation_comment import ConversationComment
from revarq.domain.models.file_status import FileStatus
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.pull_request_commit import PullRequestCommit
from revarq.domain.models.review import Review
from revarq.domain.models.review_comment import ReviewComment
from revarq.domain.models.review_state import ReviewState
from revarq.domain.models.sha import Sha

__all__ = ["pull_request_from_node"]

_CHANGE_TYPES = {
    "ADDED": FileStatus.ADDED,
    "MODIFIED": FileStatus.MODIFIED,
    "DELETED": FileStatus.REMOVED,
    "RENAMED": FileStatus.RENAMED,
    "COPIED": FileStatus.COPIED,
    "CHANGED": FileStatus.CHANGED,
}


def pull_request_from_node(node: JsonReader) -> PullRequest:
    parent_shas, merge_sha = _merge_commit_shas(node)
    created_at = node.datetime("createdAt")
    return PullRequest(
        number=node.integer("number"),
        title=node.string("title"),
        author=_author(node),
        created_at=created_at,
        merged_at=node.optional_datetime("mergedAt"),
        base_branch=node.string("baseRefName"),
        merge_commit_sha=merge_sha,
        parent_sha=parent_shas[0] if parent_shas else None,
        labels=_labels(node),
        reviews=_reviews(node),
        review_comments=_review_comments(node),
        conversation_comments=_conversation_comments(node),
        commits=_commits(node),
        files=_files(node),
        id=optional_text(node, "id"),
        author_association=optional_text(node, "authorAssociation"),
        merged_by=optional_login(node, "mergedBy"),
        parent_shas=parent_shas,
        merge_commit_subject=_merge_commit_subject(node),
        additions=optional_integer(node, "additions"),
        deletions=optional_integer(node, "deletions"),
        changed_files=optional_integer(node, "changedFiles"),
        commit_count=_commit_count(node),
        is_draft=node.boolean("isDraft") if node.has("isDraft") else False,
        ready_for_review_at=ready_for_review_at(node, created_at),
        truncated=truncated(node),
    )


def _nodes(node: JsonReader, connection: str) -> tuple[JsonReader, ...]:
    reader = node.optional_child(connection)
    if reader is None:
        raise PermanentError(f"{node.path}.{connection}: connection is null")
    return reader.children("nodes")


def _author(node: JsonReader) -> Account | None:
    return account_from_actor(node.optional_child("author"))


def _merge_commit_shas(node: JsonReader) -> tuple[tuple[Sha, ...], Sha | None]:
    merge_commit = node.optional_child("mergeCommit")
    if merge_commit is None:
        return (), None
    parents = tuple(Sha(parent.string("oid")) for parent in _nodes(merge_commit, "parents"))
    return parents, Sha(merge_commit.string("oid"))


def _merge_commit_subject(node: JsonReader) -> str | None:
    merge_commit = node.optional_child("mergeCommit")
    return None if merge_commit is None else optional_text(merge_commit, "messageHeadline")


def _commit_count(node: JsonReader) -> int | None:
    commits = node.optional_child("commits")
    return None if commits is None else optional_integer(commits, "totalCount")


def _labels(node: JsonReader) -> tuple[str, ...]:
    return tuple(label.string("name") for label in _nodes(node, "labels"))


def _reviews(node: JsonReader) -> tuple[Review, ...]:
    submitted = [
        (review, submitted_at)
        for review in _nodes(node, "reviews")
        if (submitted_at := review.optional_datetime("submittedAt")) is not None
    ]
    return tuple(_review(review, submitted_at) for review, submitted_at in submitted)


def _review(review: JsonReader, submitted_at: datetime) -> Review:
    return Review(
        author=_author(review),
        submitted_at=submitted_at,
        body=review.string("body"),
        id=optional_text(review, "id"),
        state=_review_state(review),
        commit_sha=_review_commit(review),
        author_association=optional_text(review, "authorAssociation"),
    )


def _review_state(review: JsonReader) -> ReviewState | None:
    raw = optional_text(review, "state")
    return None if raw is None else require_enum(ReviewState, raw, f"{review.path}.state")


def _review_commit(review: JsonReader) -> Sha | None:
    commit = review.optional_child("commit") if review.has("commit") else None
    return None if commit is None else Sha(commit.string("oid"))


def _review_comments(node: JsonReader) -> tuple[ReviewComment, ...]:
    return tuple(
        _review_comment(comment, thread)
        for thread in _nodes(node, "reviewThreads")
        for comment in thread_comment_nodes(thread)
    )


def _review_comment(comment: JsonReader, thread: JsonReader) -> ReviewComment:
    thread_path = thread.optional_string("path")
    path = thread_path if thread_path is not None else comment.string("path")
    resolved = thread.boolean("isResolved") if thread.has("isResolved") else False
    return ReviewComment(
        author=_author(comment),
        path=path,
        created_at=comment.datetime("createdAt"),
        body=comment.string("body") if comment.has("body") else "",
        id=optional_text(comment, "id"),
        line=_line(comment),
        thread_id=optional_text(thread, "id"),
        review_id=_reference_id(comment, "pullRequestReview"),
        in_reply_to=_reference_id(comment, "replyTo"),
        outdated=thread.boolean("isOutdated") if thread.has("isOutdated") else False,
        resolved=resolved,
        resolved_by=optional_login(thread, "resolvedBy") if resolved else None,
        author_association=optional_text(comment, "authorAssociation"),
    )


def _line(comment: JsonReader) -> int | None:
    line = optional_integer(comment, "line")
    return line if line is not None and line >= 1 else None


def _reference_id(comment: JsonReader, key: str) -> str | None:
    reference = comment.optional_child(key) if comment.has(key) else None
    return None if reference is None else reference.string("id")


def _conversation_comments(node: JsonReader) -> tuple[ConversationComment, ...]:
    return tuple(
        ConversationComment(
            author=_author(comment),
            created_at=comment.datetime("createdAt"),
            body=comment.string("body") if comment.has("body") else "",
            id=optional_text(comment, "id"),
            author_association=optional_text(comment, "authorAssociation"),
        )
        for comment in _nodes(node, "comments")
    )


def _commits(node: JsonReader) -> tuple[PullRequestCommit, ...]:
    commits = (item.child("commit") for item in _nodes(node, "commits"))
    return tuple(
        PullRequestCommit(
            sha=Sha(commit.string("oid")),
            committed_at=commit.datetime("committedDate"),
            author_login=_commit_author_login(commit),
        )
        for commit in commits
    )


def _commit_author_login(commit: JsonReader) -> str | None:
    author = commit.optional_child("author") if commit.has("author") else None
    return None if author is None else optional_login(author, "user")


def _files(node: JsonReader) -> tuple[ChangedFile, ...]:
    merged: dict[str, ChangedFile] = {}
    for file in _nodes(node, "files"):
        current = ChangedFile(
            path=file.string("path"),
            additions=file.integer("additions"),
            deletions=file.integer("deletions"),
            status=_file_status(file),
        )
        previous = merged.get(current.path)
        # o GitHub lista duas vezes o caminho trocado de arquivo para link simbólico (DELETED +
        # ADDED) e conta um arquivo só em changedFiles: junta numa troca de tipo
        merged[current.path] = current if previous is None else _type_change(previous, current)
    return tuple(merged.values())


def _type_change(first: ChangedFile, second: ChangedFile) -> ChangedFile:
    return ChangedFile(
        path=first.path,
        additions=first.additions + second.additions,
        deletions=first.deletions + second.deletions,
        status=FileStatus.CHANGED,
    )


def _file_status(file: JsonReader) -> FileStatus | None:
    raw = optional_text(file, "changeType")
    if raw is None:
        return None
    if raw not in _CHANGE_TYPES:
        raise PermanentError(f"{file.path}.changeType: unknown change type {raw!r}")
    return _CHANGE_TYPES[raw]
