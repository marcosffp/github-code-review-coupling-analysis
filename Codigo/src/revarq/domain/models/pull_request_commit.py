"""Commit pertencente a um PR."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.models.invariants import require_optional_non_blank
from revarq.domain.models.sha import Sha
from revarq.domain.models.timestamps import require_aware

__all__ = ["PullRequestCommit"]


@dataclass(frozen=True, slots=True)
class PullRequestCommit:
    sha: Sha
    committed_at: datetime
    author_login: str | None = None

    def __post_init__(self) -> None:
        require_aware(self.committed_at, "committed_at")
        require_optional_non_blank(self.author_login, "author_login")
