"""Porta de acesso local ao código de um SHA."""

from pathlib import Path
from typing import Protocol

from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha

__all__ = ["RepositoryCheckout"]


class RepositoryCheckout(Protocol):
    def checkout(self, repo: RepoId, sha: Sha) -> Path:
        """Deixa o código do SHA disponível localmente e devolve a pasta raiz.

        SHA desconhecido ou falha de clone ou de fetch levantam ``PermanentError``;
        git ausente levanta ``ConfigurationError``.
        """
        ...

    def tracked_files(self, path: Path) -> tuple[str, ...]:
        """Caminhos relativos dos arquivos rastreados do checkout.

        Os caminhos são canônicos, separados por ``/`` e ordenados. Falha do git
        levanta ``PermanentError``; git ausente levanta ``ConfigurationError``.
        """
        ...
