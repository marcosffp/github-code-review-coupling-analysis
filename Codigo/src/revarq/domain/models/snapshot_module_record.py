"""Linha de ``snapshot_modulos_Pn``: arquivos de produção de um módulo em um snapshot."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_non_blank, require_non_negative
from revarq.domain.models.repo_id import RepoId

__all__ = ["SnapshotModuleRecord"]


@dataclass(frozen=True, slots=True)
class SnapshotModuleRecord:
    """Número de arquivos de produção do módulo no snapshot, com o layout congelado.

    Todo módulo do layout tem linha em todo snapshot; zero arquivos significa que o módulo
    ainda não existia (ou já não existe) naquela janela.
    """

    repo_id: RepoId
    window: int
    module: str
    file_count: int

    def __post_init__(self) -> None:
        if isinstance(self.window, bool) or self.window < 1:
            raise ContractViolation(f"snapshot window must be >= 1, got {self.window}")
        require_non_blank(self.module, "module")
        require_non_negative(self.file_count, "file_count")
