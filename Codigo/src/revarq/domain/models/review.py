"""Review enviado num PR."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.models.account import Account
from revarq.domain.models.timestamps import require_aware

__all__ = ["Review"]


@dataclass(frozen=True, slots=True)
class Review:
    author: Account | None
    submitted_at: datetime
    body: str = ""

    def __post_init__(self) -> None:
        require_aware(self.submitted_at, "submitted_at")

    @property
    def has_text(self) -> bool:
        return self.body.strip() != ""
