"""Porta que lista os arquivos rastreados de um commit, sem checkout."""

from collections.abc import Collection
from pathlib import Path
from typing import Protocol

__all__ = ["CommitFileLister"]


class CommitFileLister(Protocol):
    def files(self, repo_dir: Path, commit: str) -> Collection[str]:
        """Caminhos dos arquivos do ``commit`` (``git ls-tree -r``), sem submódulos.

        O commit precisa estar no clone (a extração local ao diff o busca antes). Falha do
        git levanta ``PermanentError``.
        """
        ...
