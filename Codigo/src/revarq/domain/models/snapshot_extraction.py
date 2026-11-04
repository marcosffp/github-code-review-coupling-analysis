"""Resultado da extração completa de um snapshot, com os imports que não viraram aresta.

Diferente de ``Extraction`` (que só conta os não resolvidos), aqui cada import sem arquivo
guarda o arquivo de origem, o tipo e o especificador, para o registro por tipo com exemplos.
"""

from dataclasses import dataclass

from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.import_edges import UnresolvedKind
from revarq.domain.models.invariants import require_non_blank, require_relative_path

__all__ = ["SnapshotExtraction", "UnresolvedImport"]


@dataclass(frozen=True, slots=True, order=True)
class UnresolvedImport:
    source: str
    kind: UnresolvedKind
    specifier: str

    def __post_init__(self) -> None:
        require_relative_path(self.source, "source")
        require_non_blank(self.specifier, "specifier")


@dataclass(frozen=True, slots=True)
class SnapshotExtraction:
    """Arestas brutas da ferramenta e os imports não resolvidos.

    ``unresolved`` é ``None`` quando a ferramenta não produziu o registro dos não resolvidos;
    isso é diferente de uma tupla vazia (registro gerado, nada a registrar). ``unparsed`` são os
    arquivos de código que o extrator não conseguiu ler (erro de sintaxe) e ``scanned`` o total
    examinado, ou 0 se a ferramenta não informa.
    """

    tool: str
    edges: tuple[FileEdge, ...]
    unresolved: tuple[UnresolvedImport, ...] | None = None
    unparsed: tuple[str, ...] = ()
    scanned: int = 0

    def __post_init__(self) -> None:
        require_non_blank(self.tool, "tool")
        object.__setattr__(self, "edges", tuple(sorted(set(self.edges))))
        object.__setattr__(self, "unparsed", tuple(sorted(set(self.unparsed))))
        if self.unresolved is not None:
            object.__setattr__(self, "unresolved", tuple(sorted(set(self.unresolved))))
