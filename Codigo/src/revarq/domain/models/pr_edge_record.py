"""Linha de ``pr_arestas_Pn`` (protocolo 7.9): respostas de acoplamento em camadas de um PR."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import (
    require_finite,
    require_non_blank,
    require_non_negative,
)
from revarq.domain.models.pr_edge_status import PrEdgeStatus
from revarq.domain.models.repo_id import RepoId

__all__ = ["PullRequestEdgeRecord"]


@dataclass(frozen=True, slots=True)
class PullRequestEdgeRecord:
    """Churn de arestas do PR entre o commit pai e o commit de merge, restrito às arestas de
    saída dos arquivos de produção que o PR alterou (extração local ao diff).

    Por ``status``:

    - ``ok``: as quatro respostas e as quatro versões por arquivo existem
      (``production_files`` >= 1);
    - ``falha``: ``reason`` explica e nenhuma resposta, nem ``creates_or_removes_module`` nem
      ``unresolved``, existe (vazio, e não zero, para não parecer uma medida);
    - ``sem_arquivos_de_producao``: respostas zero, sem versões por arquivo e sem motivo.

    A coerência entre as respostas (total = entre + intra, delta limitado pelo entre) é
    conferida pela regra de validação ``pr_edges_consistency``, não aqui.
    """

    repo_id: RepoId
    pr_id: int
    status: PrEdgeStatus
    reason: str | None
    churn_total: int | None
    churn_between: int | None
    churn_within: int | None
    boundary_delta: int | None
    churn_total_per_file: float | None
    churn_between_per_file: float | None
    churn_within_per_file: float | None
    boundary_delta_per_file: float | None
    production_files: int
    touched_modules: tuple[str, ...]
    creates_or_removes_module: bool | None
    large: bool
    unresolved: int | None
    elapsed_ms: int

    def __post_init__(self) -> None:
        require_non_negative(self.pr_id, "pr_id")
        require_non_negative(self.production_files, "production_files")
        require_non_negative(self.elapsed_ms, "elapsed_ms")
        self._require_valid_numbers()
        if self.status is PrEdgeStatus.OK:
            self._require_ok()
        elif self.status is PrEdgeStatus.FAILURE:
            self._require_failure()
        else:
            self._require_no_production_files()

    @property
    def counts(self) -> tuple[int | None, ...]:
        return (self.churn_total, self.churn_between, self.churn_within, self.boundary_delta)

    @property
    def per_file(self) -> tuple[float | None, ...]:
        return (
            self.churn_total_per_file,
            self.churn_between_per_file,
            self.churn_within_per_file,
            self.boundary_delta_per_file,
        )

    def _require_valid_numbers(self) -> None:
        for name in ("churn_total", "churn_between", "churn_within", "unresolved"):
            value = getattr(self, name)
            if value is not None:
                require_non_negative(value, name)
        for value in self.per_file:
            if value is not None:
                require_finite(value, "per-file response")

    def _require_ok(self) -> None:
        if self.reason is not None:
            raise ContractViolation(f"PR {self.pr_id}: an ok row has no reason")
        if None in self.counts or None in self.per_file:
            raise ContractViolation(f"PR {self.pr_id}: an ok row needs every response")
        if self.production_files < 1:
            raise ContractViolation(f"PR {self.pr_id}: an ok row needs production files")
        if self.creates_or_removes_module is None or self.unresolved is None:
            raise ContractViolation(f"PR {self.pr_id}: an ok row needs the module mark")

    def _require_failure(self) -> None:
        if self.reason is None:
            raise ContractViolation(f"PR {self.pr_id}: a failed row needs a reason")
        require_non_blank(self.reason, "reason")
        present = (*self.counts, *self.per_file, self.creates_or_removes_module, self.unresolved)
        if any(value is not None for value in present):
            raise ContractViolation(f"PR {self.pr_id}: a failed row has no responses")

    def _require_no_production_files(self) -> None:
        if self.reason is not None or self.production_files != 0:
            raise ContractViolation(
                f"PR {self.pr_id}: a row without production files has no reason and no files"
            )
        if any(value != 0 for value in self.counts) or any(v is not None for v in self.per_file):
            raise ContractViolation(
                f"PR {self.pr_id}: a row without production files has zero responses"
            )
