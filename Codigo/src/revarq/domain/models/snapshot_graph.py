"""Tudo o que a etapa grava para um snapshot: arestas, registro de não resolvidos e módulos."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.import_edges import UnresolvedKind
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.snapshot_edge_record import SnapshotEdgeRecord
from revarq.domain.models.snapshot_module_record import SnapshotModuleRecord
from revarq.domain.models.unresolved_import_record import UnresolvedImportRecord

__all__ = ["SnapshotGraph"]


@dataclass(frozen=True, slots=True)
class SnapshotGraph:
    """O grafo de ``repo_id`` na janela ``window``.

    Garante o registro obrigatório (L14): ``unresolved`` tem exatamente uma linha por tipo de
    import não resolvido, mesmo com contagem zero, então um snapshot sem registro não existe.
    Todas as linhas pertencem ao mesmo snapshot.
    """

    repo_id: RepoId
    window: int
    edges: tuple[SnapshotEdgeRecord, ...]
    unresolved: tuple[UnresolvedImportRecord, ...]
    modules: tuple[SnapshotModuleRecord, ...]

    def __post_init__(self) -> None:
        for rows in (self.edges, self.unresolved, self.modules):
            for row in rows:
                if (row.repo_id, row.window) != (self.repo_id, self.window):
                    raise ContractViolation(
                        f"{self.repo_id.value}@W{self.window}: a row belongs to another snapshot "
                        f"({row.repo_id.value}@W{row.window})"
                    )
        kinds = sorted(row.kind.value for row in self.unresolved)
        if kinds != sorted(kind.value for kind in UnresolvedKind):
            raise ContractViolation(
                f"{self.repo_id.value}@W{self.window}: the unresolved-imports log must have one "
                f"row per kind, got {kinds}"
            )
