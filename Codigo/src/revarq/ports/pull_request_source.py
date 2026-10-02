"""Porta de PRs integrados numa branch."""

from datetime import datetime
from typing import Protocol

from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId

__all__ = ["PullRequestSource"]


class PullRequestSource(Protocol):
    def merged_between(
        self, repo: RepoId, base_branch: str, start: datetime, end: datetime
    ) -> tuple[PullRequest, ...]:
        """PRs integrados em ``base_branch`` no intervalo ``(start, end]``.

        A ordem é por ``number``. PRs anômalos são descartados e registrados.
        """
        ...
