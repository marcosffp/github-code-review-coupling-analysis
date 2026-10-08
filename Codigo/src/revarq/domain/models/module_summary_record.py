"""Linha de ``modulos_resumo_Pn``: estatísticas do layout congelado de um repositório."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_non_negative, require_unit_interval
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha

__all__ = ["ModuleSummaryRecord"]


@dataclass(frozen=True, slots=True)
class ModuleSummaryRecord:
    """Snapshot de origem do layout e as estatísticas para a seleção futura.

    ``production_files`` conta os arquivos de produção do escopo das regras de módulo e
    ``unowned_files`` os que não têm módulo. ``largest_share`` é a fração dos primeiros que está
    no maior módulo, ausente quando não há arquivo.
    """

    repo_id: RepoId
    window: int
    sha: Sha
    module_count: int
    production_files: int
    unowned_files: int
    largest_share: float | None

    def __post_init__(self) -> None:
        if self.window < 1:
            raise ContractViolation(f"window must be at least 1, got {self.window}")
        require_non_negative(self.module_count, "module_count")
        require_non_negative(self.production_files, "production_files")
        require_non_negative(self.unowned_files, "unowned_files")
        if self.unowned_files > self.production_files:
            raise ContractViolation("unowned_files must not exceed production_files")
        if self.largest_share is not None:
            require_unit_interval(self.largest_share, "largest_share")
