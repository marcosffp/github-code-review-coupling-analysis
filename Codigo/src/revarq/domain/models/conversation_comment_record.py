"""Linha de ``comentarios_conversa_Pn`` (protocolo 7.6): um comentário da conversa do PR."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.models.account import AccountKind
from revarq.domain.models.comment_author import counts_as_human_comment
from revarq.domain.models.invariants import (
    require_non_blank,
    require_non_negative,
    require_optional_non_blank,
)
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.timestamps import require_aware

__all__ = ["ConversationCommentRecord"]


@dataclass(frozen=True, slots=True)
class ConversationCommentRecord:
    repo_id: RepoId
    pr_id: int
    comment_id: str
    author_login: str
    author_kind: AccountKind
    author_association: str | None
    author_is_bot: bool
    author_is_pr_author: bool
    body: str
    created_at: datetime

    def __post_init__(self) -> None:
        require_non_negative(self.pr_id, "pr_id")
        require_non_blank(self.comment_id, "comment_id")
        require_non_blank(self.author_login, "author_login")
        require_optional_non_blank(self.author_association, "author_association")
        require_aware(self.created_at, "created_at")

    @property
    def counts_as_human_comment(self) -> bool:
        return counts_as_human_comment(
            self.author_login, is_bot=self.author_is_bot, is_pr_author=self.author_is_pr_author
        )
