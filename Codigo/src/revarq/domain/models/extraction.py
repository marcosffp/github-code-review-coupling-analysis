"""Resultado de um extrator de dependências, com a ferramenta e a versão."""

from dataclasses import dataclass

from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.invariants import require_non_blank

__all__ = ["Extraction"]


@dataclass(frozen=True, slots=True)
class Extraction:
    tool: str
    edges: tuple[FileEdge, ...]

    def __post_init__(self) -> None:
        require_non_blank(self.tool, "tool")
        object.__setattr__(self, "edges", tuple(self.edges))
