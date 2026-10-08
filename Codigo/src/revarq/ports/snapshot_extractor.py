"""Porta de extração completa de um snapshot, com o registro dos imports não resolvidos."""

from pathlib import Path
from typing import Protocol

from revarq.domain.models.snapshot_extraction import SnapshotExtraction

__all__ = ["SnapshotExtractor"]


class SnapshotExtractor(Protocol):
    def extract(self, root: Path, files: tuple[str, ...]) -> SnapshotExtraction:
        """Arestas arquivo→arquivo do checkout em ``root`` e os imports que não viraram aresta.

        As arestas são brutas: o filtro de produção e a atribuição de módulos são do grafo do
        snapshot. ``unresolved`` deve vir preenchido (vazio se não houve nenhum); ``None`` diz
        que a ferramenta não gerou o registro, e então a unidade falha. Falha da ferramenta ou
        saída inválida levantam ``PermanentError``; executável ausente levanta
        ``ConfigurationError``.
        """
        ...
