"""Linha de ``arestas_snapshot_Pn``: uma aresta do grafo de um snapshot, com o módulo das pontas."""

from dataclasses import dataclass
from enum import StrEnum

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import (
    require_non_blank,
    require_optional_non_blank,
    require_relative_path,
)
from revarq.domain.models.repo_id import RepoId

__all__ = ["SnapshotEdgeKind", "SnapshotEdgeRecord"]


class SnapshotEdgeKind(StrEnum):
    """Tipo da aresta (protocolo 6.2); o valor é o texto gravado em ``tipo``."""

    INTRA = "intra"
    BETWEEN = "entre"
    IGNORED = "ignorada"

    @staticmethod
    def of(source_module: str | None, target_module: str | None) -> "SnapshotEdgeKind":
        """``intra`` se as pontas têm o mesmo módulo, ``entre`` se diferem, ``ignorada`` se uma
        delas não tem módulo."""
        if source_module is None or target_module is None:
            return SnapshotEdgeKind.IGNORED
        if source_module == target_module:
            return SnapshotEdgeKind.INTRA
        return SnapshotEdgeKind.BETWEEN


@dataclass(frozen=True, slots=True)
class SnapshotEdgeRecord:
    """Aresta dirigida arquivo → arquivo entre dois arquivos de produção do snapshot.

    ``source_module`` e ``target_module`` vêm do layout congelado e ficam vazios (``None``) para
    um arquivo de produção sem módulo; ``kind`` precisa concordar com eles.
    """

    repo_id: RepoId
    window: int
    source_file: str
    target_file: str
    source_module: str | None
    target_module: str | None
    kind: SnapshotEdgeKind
    extractor: str

    def __post_init__(self) -> None:
        if isinstance(self.window, bool) or self.window < 1:
            raise ContractViolation(f"snapshot window must be >= 1, got {self.window}")
        require_relative_path(self.source_file, "source_file")
        require_relative_path(self.target_file, "target_file")
        require_optional_non_blank(self.source_module, "source_module")
        require_optional_non_blank(self.target_module, "target_module")
        require_non_blank(self.extractor, "extractor")
        expected = SnapshotEdgeKind.of(self.source_module, self.target_module)
        if self.kind is not expected:
            raise ContractViolation(
                f"{self.source_file} -> {self.target_file}: kind {self.kind.value!r} "
                f"contradicts the modules (expected {expected.value!r})"
            )
