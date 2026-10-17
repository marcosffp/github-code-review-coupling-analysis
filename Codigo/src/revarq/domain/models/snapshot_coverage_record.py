"""Linha de ``snapshot_cobertura``: quantos arquivos de produção do snapshot o extrator leu."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_non_negative
from revarq.domain.models.repo_id import RepoId

__all__ = ["SnapshotCoverageRecord"]


@dataclass(frozen=True, slots=True)
class SnapshotCoverageRecord:
    """Arquivos de produção com módulo e os que o extrator não leu (erro de sintaxe).

    A cobertura de parse (``(produção - não lidos) / produção``) decide se as métricas de
    estrutura do snapshot valem: abaixo de 90% a métrica é ``NA`` (documento v1.3, 3.4).
    """

    repo_id: RepoId
    window: int
    production_files: int
    unparsed_files: int

    def __post_init__(self) -> None:
        if isinstance(self.window, bool) or self.window < 1:
            raise ContractViolation(f"snapshot window must be >= 1, got {self.window}")
        require_non_negative(self.production_files, "production_files")
        require_non_negative(self.unparsed_files, "unparsed_files")
        if self.unparsed_files > self.production_files:
            raise ContractViolation("more unparsed files than production files")

    @property
    def parsed_files(self) -> int:
        return self.production_files - self.unparsed_files
