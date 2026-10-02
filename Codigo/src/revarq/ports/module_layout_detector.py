"""Porta de detecção dos módulos (D2) de um checkout."""

from pathlib import Path
from typing import Protocol

from revarq.domain.models.module_layout import ModuleLayout

__all__ = ["ModuleLayoutDetector"]


class ModuleLayoutDetector(Protocol):
    def detect(self, root: Path, files: tuple[str, ...]) -> ModuleLayout:
        """Módulos do checkout em ``root``, a partir dos arquivos rastreados.

        O resultado ainda passa por ``production_layout``. Falha da ferramenta ou
        saída inválida levantam ``PermanentError``; executável ausente levanta
        ``ConfigurationError``.
        """
        ...
