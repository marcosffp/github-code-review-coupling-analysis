"""Porta de extração de imports restrita aos arquivos que um PR alterou."""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Protocol

from revarq.domain.models.import_edges import OutEdges

__all__ = ["DiffImportExtractor"]


class DiffImportExtractor(Protocol):
    def extract(self, repo_dir: Path, commit: str, paths: Sequence[str]) -> Mapping[str, OutEdges]:
        """Arestas de saída dos ``paths`` no ``commit``, resolvidas contra a árvore dele.

        Não faz checkout. O resultado tem um ``OutEdges`` por caminho que existe no commit e é
        arquivo de código (Python ou TypeScript/JavaScript); caminhos ausentes no commit
        (removidos) ou de outro tipo ficam de fora. Import que não resolve vira
        ``Unresolved`` dentro do ``OutEdges``, nunca exceção. Falha do git ou da ferramenta
        levanta ``PermanentError``; executável ausente levanta ``ConfigurationError``.
        """
        ...

    def extract_many(
        self, repo_dir: Path, requests: Mapping[str, Sequence[str]]
    ) -> Mapping[str, Mapping[str, OutEdges]]:
        """Como ``extract``, para vários commits de uma vez: ``commit -> caminhos``.

        Os blobs de todos os commits são lidos e buscados num único lote, e a ferramenta de
        imports roda uma vez. É o modo de uso por PR (commit pai e commit de merge).
        """
        ...
