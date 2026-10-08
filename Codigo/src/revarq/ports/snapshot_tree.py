"""Porta da árvore de arquivos do último snapshot de um repositório."""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha

__all__ = ["SnapshotTree", "SnapshotTreeSource"]


@dataclass(frozen=True, slots=True)
class SnapshotTree:
    """Snapshot (janela e commit) e os arquivos rastreados dele, com a pasta do checkout.

    ``files`` são caminhos relativos canônicos, ordenados. A pasta ``root`` serve para ler
    manifestos (``package.json``); nenhum outro arquivo é lido.
    """

    window: int
    sha: Sha
    root: Path
    files: tuple[str, ...]


class SnapshotTreeSource(Protocol):
    def last_snapshot(self, repo: RepoId) -> SnapshotTree:
        """Árvore de arquivos do último snapshot (a janela de maior número) do repositório.

        Repositório sem snapshot, ou falha do git, levantam ``PermanentError``; git ausente
        levanta ``ConfigurationError``.
        """
        ...
