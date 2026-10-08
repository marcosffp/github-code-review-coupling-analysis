"""Porta de PRs integrados numa branch."""

from collections.abc import Collection
from datetime import datetime
from typing import Protocol

from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId

__all__ = ["PullRequestSource"]


class PullRequestSource(Protocol):
    def merged_between(
        self,
        repo: RepoId,
        base_branch: str,
        start: datetime,
        end: datetime,
        *,
        known: Collection[int] = (),
    ) -> tuple[PullRequest, ...]:
        """PRs integrados em ``base_branch`` no intervalo ``(start, end]``.

        A ordem é por ``number``. PRs anômalos são descartados e registrados.

        ``known`` são os números de PRs que o chamador já tem gravados: eles ficam fora do
        resultado e a fonte não gasta requisições para completá-los (a retomada de uma coleta
        não busca de novo o que já foi gravado).
        """
        ...
