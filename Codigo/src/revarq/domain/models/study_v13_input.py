"""Dados das análises v1.3 (RQ3 e RQ4), lidos uma vez e compartilhados."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.study_metrics_records import (
    ModulePairRecord,
    ModuleTotalRecord,
    ReliabilityRecord,
    RepositoryReviewRecord,
    RepositoryWindowRecord,
)

__all__ = ["StudyV13Input"]


@dataclass(frozen=True, slots=True, eq=False)
class StudyV13Input:
    """Os pares módulo x snapshots (RQ3), as janelas por repositório (RQ4) e a confiabilidade.

    Tabelas vazias não são erro na leitura: cada análise exige a sua com ``require_*``.
    """

    module_pairs: tuple[ModulePairRecord, ...]
    repository_windows: tuple[RepositoryWindowRecord, ...]
    reliability: tuple[ReliabilityRecord, ...]
    repositories: tuple[RepositoryReviewRecord, ...] = ()
    module_totals: tuple[ModuleTotalRecord, ...] = ()

    def require_module_pairs(self) -> tuple[ModulePairRecord, ...]:
        if not self.module_pairs:
            raise ContractViolation(
                "no metricas_modulo_par rows; run revarq-compute-study-metrics "
                "(after revarq-extract-snapshot-edges with snapshot_grid = calendar)"
            )
        return self.module_pairs

    def require_repository_windows(self) -> tuple[RepositoryWindowRecord, ...]:
        if not self.repository_windows:
            raise ContractViolation(
                "no metricas_repo_janela rows; run revarq-compute-study-metrics first"
            )
        return self.repository_windows

    def require_repositories(self) -> tuple[RepositoryReviewRecord, ...]:
        if not self.repositories:
            raise ContractViolation(
                "no metricas_repositorio rows; run revarq-compute-study-metrics first"
            )
        return self.repositories

    def require_module_totals(self) -> tuple[ModuleTotalRecord, ...]:
        if not self.module_totals:
            raise ContractViolation(
                "no metricas_modulo_total rows; run revarq-compute-study-metrics "
                "(after revarq-extract-snapshot-edges with snapshot_grid = calendar)"
            )
        return self.module_totals

    def rq4_reliability(self) -> ReliabilityRecord | None:
        return next((row for row in self.reliability if row.scope == "rq4"), None)
