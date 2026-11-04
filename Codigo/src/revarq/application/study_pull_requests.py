"""Remonta o ``PullRequest`` de domínio a partir das tabelas gravadas pelo funil.

As métricas v1.3 (``domain/study``) são funções puras sobre ``PullRequest``. O funil grava cada PR
em linhas (PR, arquivos, reviews, comentários, commits); aqui elas voltam a ser o agregado, sem
perder nada que as métricas usam. A classificação de arquivo de produção é a gravada na coleta
(``pr_arquivos.producao``), a mesma que alimentou o gate do funil.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from revarq.domain.models.account import Account
from revarq.domain.models.changed_file import ChangedFile
from revarq.domain.models.conversation_comment import ConversationComment
from revarq.domain.models.conversation_comment_record import ConversationCommentRecord
from revarq.domain.models.inline_comment_record import InlineCommentRecord
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.pull_request_commit import PullRequestCommit
from revarq.domain.models.pull_request_commit_record import PullRequestCommitRecord
from revarq.domain.models.pull_request_file_record import PullRequestFileRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.review import Review
from revarq.domain.models.review_comment import ReviewComment
from revarq.domain.models.review_record import ReviewRecord

__all__ = ["StoredPullRequest", "rebuild_pull_requests"]

type _Key = tuple[str, int]
type _Child = (
    PullRequestFileRecord
    | ReviewRecord
    | InlineCommentRecord
    | ConversationCommentRecord
    | PullRequestCommitRecord
)


@dataclass(frozen=True, slots=True)
class StoredPullRequest:
    """O PR remontado, os seus arquivos de produção e a linha de ``pr_dados`` de origem."""

    pull_request: PullRequest
    production_paths: frozenset[str]
    record: PullRequestRecord


def rebuild_pull_requests(  # noqa: PLR0913, PLR0917 - uma tabela por parâmetro
    records: Iterable[PullRequestRecord],
    files: Iterable[PullRequestFileRecord],
    reviews: Iterable[ReviewRecord],
    inline_comments: Iterable[InlineCommentRecord],
    conversation_comments: Iterable[ConversationCommentRecord],
    commits: Iterable[PullRequestCommitRecord],
) -> list[StoredPullRequest]:
    """Um ``StoredPullRequest`` por linha de ``pr_dados``, na ordem de ``repo_id`` e ``pr_id``."""
    files_by = _group(files)
    reviews_by = _group(reviews)
    inline_by = _group(inline_comments)
    conversation_by = _group(conversation_comments)
    commits_by = _group(commits)
    result: list[StoredPullRequest] = []
    for record in sorted(records, key=lambda r: (r.repo_id.value, r.pr_id)):
        key = (record.repo_id.value, record.pr_id)
        file_rows = files_by.get(key, [])
        pull_request = PullRequest(
            number=record.pr_id,
            title=record.title,
            author=_account(record.author_login, record.author_is_bot),
            created_at=record.created_at,
            merged_at=record.merged_at,
            base_branch=record.base_ref,
            merge_commit_sha=record.merge_commit_sha,
            parent_sha=record.parent_sha,
            reviews=tuple(_review(row) for row in reviews_by.get(key, [])),
            review_comments=tuple(_inline(row) for row in inline_by.get(key, [])),
            conversation_comments=tuple(_conversation(row) for row in conversation_by.get(key, [])),
            commits=tuple(
                _commit(row) for row in sorted(commits_by.get(key, []), key=lambda r: r.position)
            ),
            files=tuple(_file(row) for row in file_rows),
            ready_for_review_at=record.ready_for_review_at,
            truncated=record.truncated,
        )
        production = frozenset(row.path for row in file_rows if row.is_production)
        result.append(StoredPullRequest(pull_request, production, record))
    return result


def _group[T: _Child](rows: Iterable[T]) -> dict[_Key, list[T]]:
    grouped: dict[_Key, list[T]] = defaultdict(list)
    for row in rows:
        grouped[(row.repo_id.value, row.pr_id)].append(row)
    return grouped


def _account(login: str, is_bot: bool) -> Account:
    return Account(login, is_bot_type=is_bot)


def _review(row: ReviewRecord) -> Review:
    return Review(
        author=_account(row.author_login, row.author_is_bot),
        submitted_at=row.submitted_at,
        body=row.body,
        id=row.review_id,
        state=row.state,
        commit_sha=row.commit_sha,
        author_association=row.author_association,
    )


def _inline(row: InlineCommentRecord) -> ReviewComment:
    return ReviewComment(
        author=_account(row.author_login, row.author_is_bot),
        path=row.path,
        created_at=row.created_at,
        body=row.body,
        id=row.comment_id,
        line=row.line,
        thread_id=row.thread_id,
        review_id=row.review_id,
        in_reply_to=row.in_reply_to,
        outdated=row.outdated,
        resolved=row.resolved,
        resolved_by=row.resolved_by,
        author_association=row.author_association,
    )


def _conversation(row: ConversationCommentRecord) -> ConversationComment:
    return ConversationComment(
        author=_account(row.author_login, row.author_is_bot),
        created_at=row.created_at,
        body=row.body,
        id=row.comment_id,
        author_association=row.author_association,
    )


def _commit(row: PullRequestCommitRecord) -> PullRequestCommit:
    return PullRequestCommit(row.sha, row.committed_at, row.author_login)


def _file(row: PullRequestFileRecord) -> ChangedFile:
    return ChangedFile(
        row.path, row.additions, row.deletions, status=row.status, previous_path=row.previous_path
    )
