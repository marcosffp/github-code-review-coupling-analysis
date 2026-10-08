"""Linha de ``commits_pr_Pn`` (protocolo 7.7): um commit de um PR."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_non_negative, require_optional_non_blank
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.timestamps import require_aware

__all__ = ["PullRequestCommitRecord"]


@dataclass(frozen=True, slots=True)
class PullRequestCommitRecord:
    """Commit do PR; ``position`` (a partir de 1) é a ordem em que o GitHub o listou."""

    repo_id: RepoId
    pr_id: int
    sha: Sha
    position: int
    committed_at: datetime
    author_login: str | None

    def __post_init__(self) -> None:
        require_non_negative(self.pr_id, "pr_id")
        if self.position < 1:
            raise ContractViolation(f"position must be at least 1, got {self.position}")
        require_aware(self.committed_at, "committed_at")
        require_optional_non_blank(self.author_login, "author_login")
