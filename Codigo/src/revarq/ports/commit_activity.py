"""Porta da contagem de commits do branch padrão, com e sem PR associado."""

from datetime import datetime
from typing import Protocol

from revarq.domain.models.commit_counts import CommitCounts
from revarq.domain.models.repo_id import RepoId

__all__ = ["CommitActivitySource"]


class CommitActivitySource(Protocol):
    def commit_counts(self, repo: RepoId, start: datetime, end: datetime) -> CommitCounts:
        """Commits do branch padrão no intervalo ``(start, end]``."""
        ...
