"""Comentário inline de revisão, preso a um arquivo."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.errors import ContractViolation
from revarq.domain.models.account import Account
from revarq.domain.models.invariants import require_non_blank, require_optional_non_blank
from revarq.domain.models.timestamps import require_aware

__all__ = ["ReviewComment"]


@dataclass(frozen=True, slots=True)
class ReviewComment:
    """Comentário inline.

    ``outdated`` e ``resolved`` vêm da thread (valem para todos os comentários dela);
    ``resolved_by`` só existe numa thread resolvida.
    """

    author: Account | None
    path: str
    created_at: datetime
    body: str = ""
    id: str | None = None
    line: int | None = None
    thread_id: str | None = None
    review_id: str | None = None
    in_reply_to: str | None = None
    outdated: bool = False
    resolved: bool = False
    resolved_by: str | None = None
    author_association: str | None = None

    def __post_init__(self) -> None:
        require_non_blank(self.path, "path")
        require_aware(self.created_at, "created_at")
        for name in ("id", "thread_id", "review_id", "in_reply_to", "resolved_by"):
            require_optional_non_blank(getattr(self, name), name)
        require_optional_non_blank(self.author_association, "author_association")
        if self.line is not None and self.line < 1:
            raise ContractViolation(f"line must be at least 1, got {self.line}")
        if self.resolved_by is not None and not self.resolved:
            raise ContractViolation("resolved_by is set but the thread is not resolved")
