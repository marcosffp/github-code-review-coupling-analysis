"""Linhas de detalhe de um PR (protocolo 7.3 a 7.7) montadas a partir do agregado."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

from revarq.domain.errors import ContractViolation
from revarq.domain.models.account import Account, AccountKind
from revarq.domain.models.changed_file import ChangedFile
from revarq.domain.models.conversation_comment import ConversationComment
from revarq.domain.models.conversation_comment_record import ConversationCommentRecord
from revarq.domain.models.inline_comment_record import InlineCommentRecord
from revarq.domain.models.language import Language
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.pull_request_bundle import PullRequestBundle
from revarq.domain.models.pull_request_commit import PullRequestCommit
from revarq.domain.models.pull_request_commit_record import PullRequestCommitRecord
from revarq.domain.models.pull_request_file_record import PullRequestFileRecord
from revarq.domain.models.pull_request_record import GHOST_LOGIN, PullRequestRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.review import Review
from revarq.domain.models.review_comment import ReviewComment
from revarq.domain.models.review_record import ReviewRecord
from revarq.domain.review_activity.authorship import is_pr_author
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.file_classification import classify_file

__all__ = ["build_pull_request_bundle"]


class _HasOptionalId(Protocol):
    @property
    def id(self) -> str | None: ...


@dataclass(frozen=True, slots=True)
class _Author:
    login: str
    kind: AccountKind
    is_bot: bool
    is_pr_author: bool


def build_pull_request_bundle(
    record: PullRequestRecord,
    pr: PullRequest,
    layout: ModuleLayout,
    language: Language,
    bots: BotDetector,
) -> PullRequestBundle:
    """A linha de ``pr_dados`` e as linhas filhas, com o texto de cada review e comentário.

    ``layout`` é o mesmo usado para ``modulos_tocados``. O arquivo de produção segue
    ``classify_file`` (protocolo 6.1), que pode ser mais estrito que o classificador usado para
    ``n_arquivos_producao``. Linha sem ``id`` na origem (nunca no GitHub) recebe um id
    sintético estável, ``<pr>:<tipo>:<posição>``, para ter chave natural. Id repetido num mesmo
    PR é ``ContractViolation``.
    """
    repo = record.repo_id
    return PullRequestBundle(
        pull_request=record,
        files=tuple(_file_row(repo, pr, file, layout, language) for file in pr.files),
        reviews=_reviews(repo, pr, bots),
        inline_comments=_inline_comments(repo, pr, bots),
        conversation_comments=_conversation_comments(repo, pr, bots),
        commits=_commits(repo, pr),
    )


def _file_row(
    repo: RepoId, pr: PullRequest, file: ChangedFile, layout: ModuleLayout, language: Language
) -> PullRequestFileRecord:
    classification = classify_file(file.path, language)
    return PullRequestFileRecord(
        repo_id=repo,
        pr_id=pr.number,
        path=file.path,
        status=file.status,
        previous_path=file.previous_path,
        additions=file.additions,
        deletions=file.deletions,
        is_production=classification.is_production,
        module=layout.module_of(file.path) if classification.is_production else None,
        exclusion_reason=classification.exclusion_reason,
    )


def _reviews(repo: RepoId, pr: PullRequest, bots: BotDetector) -> tuple[ReviewRecord, ...]:
    def row(review_id: str, review: Review) -> ReviewRecord:
        author = _author(pr, review.author, bots)
        return ReviewRecord(
            repo_id=repo,
            pr_id=pr.number,
            review_id=review_id,
            author_login=author.login,
            author_kind=author.kind,
            author_association=review.author_association,
            author_is_bot=author.is_bot,
            author_is_pr_author=author.is_pr_author,
            state=review.state,
            body=review.body,
            submitted_at=review.submitted_at,
            commit_sha=review.commit_sha,
        )

    return _with_ids(pr, "review", pr.reviews, row, lambda r: r.review_id)


def _inline_comments(
    repo: RepoId, pr: PullRequest, bots: BotDetector
) -> tuple[InlineCommentRecord, ...]:
    def row(comment_id: str, comment: ReviewComment) -> InlineCommentRecord:
        author = _author(pr, comment.author, bots)
        return InlineCommentRecord(
            repo_id=repo,
            pr_id=pr.number,
            comment_id=comment_id,
            review_id=comment.review_id,
            thread_id=comment.thread_id,
            author_login=author.login,
            author_kind=author.kind,
            author_association=comment.author_association,
            author_is_bot=author.is_bot,
            author_is_pr_author=author.is_pr_author,
            body=comment.body,
            path=comment.path,
            line=comment.line,
            created_at=comment.created_at,
            in_reply_to=comment.in_reply_to,
            outdated=comment.outdated,
            resolved=comment.resolved,
            resolved_by=comment.resolved_by,
        )

    return _with_ids(pr, "inline", pr.review_comments, row, lambda r: r.comment_id)


def _conversation_comments(
    repo: RepoId, pr: PullRequest, bots: BotDetector
) -> tuple[ConversationCommentRecord, ...]:
    def row(comment_id: str, comment: ConversationComment) -> ConversationCommentRecord:
        author = _author(pr, comment.author, bots)
        return ConversationCommentRecord(
            repo_id=repo,
            pr_id=pr.number,
            comment_id=comment_id,
            author_login=author.login,
            author_kind=author.kind,
            author_association=comment.author_association,
            author_is_bot=author.is_bot,
            author_is_pr_author=author.is_pr_author,
            body=comment.body,
            created_at=comment.created_at,
        )

    return _with_ids(pr, "conversation", pr.conversation_comments, row, lambda r: r.comment_id)


def _commits(repo: RepoId, pr: PullRequest) -> tuple[PullRequestCommitRecord, ...]:
    def row(position: int, commit: PullRequestCommit) -> PullRequestCommitRecord:
        return PullRequestCommitRecord(
            repo_id=repo,
            pr_id=pr.number,
            sha=commit.sha,
            position=position,
            committed_at=commit.committed_at,
            author_login=commit.author_login,
        )

    rows = tuple(row(position, commit) for position, commit in enumerate(pr.commits, start=1))
    _require_unique(pr, "commit", [commit.sha.value for commit in rows])
    return rows


def _with_ids[S: _HasOptionalId, T](
    pr: PullRequest,
    kind: str,
    sources: Sequence[S],
    build: Callable[[str, S], T],
    id_of: Callable[[T], str],
) -> tuple[T, ...]:
    rows = tuple(
        build(f"{pr.number}:{kind}:{position}" if source.id is None else source.id, source)
        for position, source in enumerate(sources, start=1)
    )
    _require_unique(pr, kind, [id_of(row) for row in rows])
    return rows


def _require_unique(pr: PullRequest, kind: str, ids: list[str]) -> None:
    seen: set[str] = set()
    for value in ids:
        if value in seen:
            raise ContractViolation(f"PR {pr.number}: duplicate {kind} id {value!r}")
        seen.add(value)


def _author(pr: PullRequest, account: Account | None, bots: BotDetector) -> _Author:
    return _Author(
        login=GHOST_LOGIN if account is None else account.login,
        kind=AccountKind.UNKNOWN if account is None else account.kind,
        is_bot=bots.is_bot(account),
        is_pr_author=is_pr_author(pr.author, account),
    )
