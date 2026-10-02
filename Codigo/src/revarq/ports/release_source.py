"""Porta de tags (releases) do repositório."""

from typing import Protocol

from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.tag import Tag

__all__ = ["ReleaseSource"]


class ReleaseSource(Protocol):
    def tags(self, repo: RepoId) -> tuple[Tag, ...]:
        """Tags do repositório com o SHA e a data do commit apontado.

        Tags que não apontam para um commit são descartadas e registradas.
        """
        ...
