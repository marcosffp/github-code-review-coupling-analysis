"""Comentário na conversa do PR (não inline)."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.models.account import Account
from revarq.domain.models.timestamps import require_aware

__all__ = ["ConversationComment"]


@dataclass(frozen=True, slots=True)
class ConversationComment:
    author: Account | None
    created_at: datetime

    def __post_init__(self) -> None:
        require_aware(self.created_at, "created_at")
