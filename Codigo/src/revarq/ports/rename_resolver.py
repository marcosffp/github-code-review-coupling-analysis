"""Porta que obtém, do git, os pares de renomeação entre dois commits."""

from collections.abc import Mapping
from pathlib import Path
from typing import Protocol

__all__ = ["RenameResolver"]


class RenameResolver(Protocol):
    def renames(self, repo_dir: Path, parent: str, merge: str) -> Mapping[str, str]:
        """Caminho novo -> caminho antigo dos arquivos renomeados (ou copiados) de ``parent`` a
        ``merge``, pela detecção de renomeação do git com o limiar padrão de 50% de semelhança.

        O GraphQL do GitHub não informa o caminho anterior, então é daqui que ele vem. Os dois
        commits são buscados no clone se faltarem. Falha do git (commit ausente) levanta
        ``PermanentError``.
        """
        ...
