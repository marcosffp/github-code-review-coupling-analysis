"""Porta de metadados do repositório."""

from datetime import datetime
from typing import Protocol

from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata

__all__ = ["RepositoryInfoSource"]


class RepositoryInfoSource(Protocol):
    def metadata(self, repo: RepoId) -> RepositoryMetadata: ...

    def merged_pull_request_count(self, repo: RepoId, since: datetime) -> int:
        """PRs integrados em qualquer base desde ``since`` (usado pelo C4)."""
        ...
