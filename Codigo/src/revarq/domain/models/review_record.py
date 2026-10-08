"""Linha de ``reviews_Pn`` (protocolo 7.4): um review enviado num PR, com o texto inteiro."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.models.account import AccountKind
from revarq.domain.models.invariants import (
    require_non_blank,
    require_non_negative,
    require_optional_non_blank,
)
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.review_state import ReviewState
from revarq.domain.models.sha import Sha
from revarq.domain.models.timestamps import require_aware

__all__ = ["ReviewRecord"]


@dataclass(frozen=True, slots=True)
class ReviewRecord:
    """Review de um PR. Conta apagada (ghost) tem ``author_login="ghost"`` e tipo ``unknown``."""

    repo_id: RepoId
    pr_id: int
    review_id: str
    author_login: str
    author_kind: AccountKind
    author_association: str | None
    author_is_bot: bool
    author_is_pr_author: bool
    state: ReviewState | None
    body: str
    submitted_at: datetime
    commit_sha: Sha | None

    def __post_init__(self) -> None:
        require_non_negative(self.pr_id, "pr_id")
        require_non_blank(self.review_id, "review_id")
        require_non_blank(self.author_login, "author_login")
        require_optional_non_blank(self.author_association, "author_association")
        require_aware(self.submitted_at, "submitted_at")
