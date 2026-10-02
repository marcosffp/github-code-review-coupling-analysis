"""Comentário inline de revisão, preso a um arquivo."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.models.account import Account
from revarq.domain.models.invariants import require_non_blank
from revarq.domain.models.timestamps import require_aware

__all__ = ["ReviewComment"]


@dataclass(frozen=True, slots=True)
class ReviewComment:
    author: Account | None
    path: str
    created_at: datetime

    def __post_init__(self) -> None:
        require_non_blank(self.path, "path")
        require_aware(self.created_at, "created_at")
