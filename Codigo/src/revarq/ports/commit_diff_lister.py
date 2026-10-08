"""Porta que lista os arquivos que diferem entre dois commits, sem checkout."""

from pathlib import Path
from typing import Protocol

__all__ = ["CommitDiffLister"]


class CommitDiffLister(Protocol):
    def changed_paths(self, repo_dir: Path, parent: str, merge: str) -> frozenset[str]:
        """Caminhos que diferem entre ``parent`` e ``merge`` (``git diff --name-only``).

        Sem detecção de renomeação: um arquivo renomeado aparece com o caminho antigo e o novo,
        como a lista de arquivos de um PR com ``caminho_anterior``. Os dois commits precisam
        estar no clone. Falha do git (commit ausente) levanta ``PermanentError``.
        """
        ...
