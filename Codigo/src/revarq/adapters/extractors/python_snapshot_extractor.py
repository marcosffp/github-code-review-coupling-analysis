"""Extração completa de um snapshot Python: o grimp para as arestas, ``ast`` para o registro.

As arestas são as do grimp (a mesma ferramenta do piloto). O grimp, porém, só devolve o que
ligou: um import de pacote raiz do repositório que não chegou a um arquivo some. O registro dos
não resolvidos (L14) vem de uma segunda leitura, com o ``PythonImportResolver`` compartilhado com
a extração local ao diff, que lê os módulos dos pacotes raiz e registra como ``workspace`` o que
ele não consegue ligar a um arquivo. Imports de biblioteca padrão e de terceiros não são
registrados (nem como ``externo``): não são do repositório e não geram aresta. Por isso o tipo
``externo`` sempre sai com zero em Python.
"""

from pathlib import Path
from typing import Final

from revarq.domain.models.snapshot_extraction import SnapshotExtraction, UnresolvedImport
from revarq.domain.rules.python_import_resolver import PythonImportResolver
from revarq.ports.dependency_extractor import DependencyExtractor

__all__ = ["PythonSnapshotExtractor"]

DEFAULT_MAX_FILE_BYTES: Final = 2 * 1024 * 1024


class PythonSnapshotExtractor:
    def __init__(
        self, grimp: DependencyExtractor, *, max_file_bytes: int = DEFAULT_MAX_FILE_BYTES
    ) -> None:
        self._grimp = grimp
        self._max_file_bytes = max_file_bytes

    def extract(self, root: Path, files: tuple[str, ...]) -> SnapshotExtraction:
        raw = self._grimp.extract(root, files)
        return SnapshotExtraction(
            raw.tool, raw.edges, self._unresolved(root, files), raw.unparsed, raw.scanned
        )

    def _unresolved(self, root: Path, files: tuple[str, ...]) -> tuple[UnresolvedImport, ...]:
        resolver = PythonImportResolver(files)
        found: list[UnresolvedImport] = []
        for path in files:
            source = self._read(root / path) if resolver.is_source(path) else None
            if source is not None:
                found.extend(
                    UnresolvedImport(path, item.kind, item.example)
                    for item in resolver.out_edges(path, source).unresolved
                )
        return tuple(found)

    def _read(self, path: Path) -> bytes | None:
        try:
            if path.stat().st_size > self._max_file_bytes:
                return None
            return path.read_bytes()
        except OSError:
            return None
