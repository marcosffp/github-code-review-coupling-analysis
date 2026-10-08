"""Arestas de saída de um arquivo, com os imports que não viraram aresta.

Resultado da extração local ao diff (e do resolvedor de imports compartilhado com a
extração por snapshot): para cada arquivo de origem, os arquivos internos que ele importa
e, à parte, os imports que não puderam ser ligados a um arquivo da árvore. Um import que
não resolve **nunca** vira exceção: ele é registrado em ``unresolved`` com um exemplo.
"""

from dataclasses import dataclass
from enum import StrEnum

from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.invariants import require_non_blank, require_relative_path

__all__ = ["OutEdges", "Unresolved", "UnresolvedKind"]


class UnresolvedKind(StrEnum):
    """Por que o import ficou sem arquivo (valores como no protocolo, seção 7.8).

    ``workspace``: o nome é de um pacote do workspace (ou, em Python, de um pacote raiz
    do repositório), mas nenhum arquivo foi encontrado. ``alias``: casa com ``paths`` do
    ``tsconfig``, com ``imports`` do ``package.json`` (``#x``) ou tem forma de alias
    (``@/x``, ``~/x``) e não resolveu. ``externo``: qualquer outro especificador sem
    arquivo na árvore (pacote npm, alvo relativo inexistente).
    """

    WORKSPACE = "workspace"
    ALIAS = "alias"
    EXTERNAL = "externo"


@dataclass(frozen=True, slots=True, order=True)
class Unresolved:
    kind: UnresolvedKind
    example: str

    def __post_init__(self) -> None:
        require_non_blank(self.example, "example")


@dataclass(frozen=True, slots=True)
class OutEdges:
    """Arestas de saída de ``source``: destinos ordenados, sem repetição nem auto-aresta.

    ``error`` é preenchido quando o arquivo não pôde ser lido (erro de sintaxe do Python,
    blob grande demais); nesse caso não há destinos nem imports não resolvidos.
    """

    source: str
    targets: tuple[str, ...]
    unresolved: tuple[Unresolved, ...]
    error: str | None = None

    def __post_init__(self) -> None:
        require_relative_path(self.source, "source")
        kept = {target for target in self.targets if target != self.source}
        object.__setattr__(self, "targets", tuple(sorted(kept)))
        object.__setattr__(self, "unresolved", tuple(sorted(set(self.unresolved))))

    def edges(self) -> tuple[FileEdge, ...]:
        return tuple(FileEdge(self.source, target) for target in self.targets)
