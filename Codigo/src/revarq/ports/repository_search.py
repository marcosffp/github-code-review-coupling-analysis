"""Porta de busca de repositórios candidatos."""

from typing import Protocol

from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId

__all__ = ["RepositorySearch"]


class RepositorySearch(Protocol):
    def search(self, language: Language, min_stars: int, limit: int) -> tuple[RepoId, ...]:
        """Candidatos da linguagem, ordenados por estrelas (decrescente).

        Forks e repositórios arquivados ficam de fora.
        """
        ...
