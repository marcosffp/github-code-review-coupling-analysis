"""Porta de construção do layout de módulos congelado (protocolo 6.1)."""

from pathlib import Path
from typing import Protocol

from revarq.domain.models.frozen_layout import FrozenLayout

__all__ = ["FrozenLayoutBuilder"]


class FrozenLayoutBuilder(Protocol):
    def build(self, root: Path, files: tuple[str, ...]) -> FrozenLayout:
        """Layout dos módulos da árvore de arquivos ``files`` do checkout em ``root``.

        ``files`` são os caminhos rastreados do último snapshot. O resultado só tem módulos com
        ao menos um arquivo de produção e não depende da ordem de ``files``. Manifesto
        inválido levanta ``PermanentError``.
        """
        ...
