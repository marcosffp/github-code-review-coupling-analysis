"""Resultado de um extrator de dependências, com a ferramenta e a versão.

``unresolved`` conta os imports internos distintos que o extrator reconheceu mas não
conseguiu mapear para um arquivo; eles ficam fora de ``edges``. Um import é distinto por
par (arquivo de origem, especificador), então repetir o mesmo import num arquivo conta 1.
``unparsed`` são os arquivos com erro de sintaxe que o extrator contornou e ``scanned`` o total
de arquivos de código que ele examinou (0 quando a ferramenta não informa).
"""

from dataclasses import dataclass

from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.invariants import require_non_blank, require_non_negative

__all__ = ["Extraction"]


@dataclass(frozen=True, slots=True)
class Extraction:
    tool: str
    edges: tuple[FileEdge, ...]
    unresolved: int = 0
    unparsed: tuple[str, ...] = ()
    scanned: int = 0

    def __post_init__(self) -> None:
        require_non_blank(self.tool, "tool")
        require_non_negative(self.unresolved, "unresolved")
        object.__setattr__(self, "edges", tuple(self.edges))
        object.__setattr__(self, "unparsed", tuple(sorted(set(self.unparsed))))
        require_non_negative(self.scanned, "scanned")
