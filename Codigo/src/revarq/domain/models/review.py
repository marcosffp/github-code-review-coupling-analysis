"""Review enviado num PR."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.models.account import Account
from revarq.domain.models.invariants import require_optional_non_blank
from revarq.domain.models.review_state import ReviewState
from revarq.domain.models.sha import Sha
from revarq.domain.models.timestamps import require_aware

__all__ = ["Review"]


@dataclass(frozen=True, slots=True)
class Review:
    author: Account | None
    submitted_at: datetime
    body: str = ""
    id: str | None = None
    state: ReviewState | None = None
    commit_sha: Sha | None = None
    author_association: str | None = None

    def __post_init__(self) -> None:
        require_aware(self.submitted_at, "submitted_at")
        require_optional_non_blank(self.id, "id")
        require_optional_non_blank(self.author_association, "author_association")

    @property
    def has_text(self) -> bool:
        return self.body.strip() != ""
