"""Porta de extração de dependências arquivo a arquivo."""

from pathlib import Path
from typing import Protocol

from revarq.domain.models.extraction import Extraction

__all__ = ["DependencyExtractor"]


class DependencyExtractor(Protocol):
    def extract(self, root: Path, files: tuple[str, ...]) -> Extraction:
        """Arestas arquivo→arquivo do checkout em ``root``, com a ferramenta usada.

        As arestas são brutas: o filtro de internas e de produção é
        ``internal_production_edges``. Falha da ferramenta ou saída inválida levantam
        ``PermanentError``; executável ausente levanta ``ConfigurationError``.
        """
        ...
