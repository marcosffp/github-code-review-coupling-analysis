"""Linha de ``comentarios_inline_Pn`` (protocolo 7.5): um comentário inline, com o texto inteiro."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.errors import ContractViolation
from revarq.domain.models.account import AccountKind
from revarq.domain.models.comment_author import counts_as_human_comment
from revarq.domain.models.invariants import (
    require_non_blank,
    require_non_negative,
    require_optional_non_blank,
)
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.timestamps import require_aware

__all__ = ["InlineCommentRecord"]


@dataclass(frozen=True, slots=True)
class InlineCommentRecord:
    """Comentário inline. ``outdated``, ``resolved`` e ``resolved_by`` vêm da thread."""

    repo_id: RepoId
    pr_id: int
    comment_id: str
    review_id: str | None
    thread_id: str | None
    author_login: str
    author_kind: AccountKind
    author_association: str | None
    author_is_bot: bool
    author_is_pr_author: bool
    body: str
    path: str
    line: int | None
    created_at: datetime
    in_reply_to: str | None
    outdated: bool
    resolved: bool
    resolved_by: str | None

    def __post_init__(self) -> None:
        require_non_negative(self.pr_id, "pr_id")
        require_non_blank(self.comment_id, "comment_id")
        require_non_blank(self.author_login, "author_login")
        require_non_blank(self.path, "path")
        for name in ("review_id", "thread_id", "author_association", "in_reply_to", "resolved_by"):
            require_optional_non_blank(getattr(self, name), name)
        require_aware(self.created_at, "created_at")
        if self.line is not None and self.line < 1:
            raise ContractViolation(f"line must be at least 1, got {self.line}")
        if self.resolved_by is not None and not self.resolved:
            raise ContractViolation("resolved_by is set but the thread is not resolved")

    @property
    def counts_as_human_comment(self) -> bool:
        return counts_as_human_comment(
            self.author_login, is_bot=self.author_is_bot, is_pr_author=self.author_is_pr_author
        )
