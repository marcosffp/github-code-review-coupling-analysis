"""Porta da contagem barata de PRs integrados num intervalo."""

from datetime import datetime
from typing import Protocol

from revarq.domain.models.repo_id import RepoId

__all__ = ["MergedCountSource"]


class MergedCountSource(Protocol):
    def merged_count_between(
        self, repo: RepoId, start: datetime, end: datetime, base_branch: str | None = None
    ) -> int:
        """PRs integrados em ``[start, end]``, de qualquer base ou só da ``base_branch``."""
        ...
