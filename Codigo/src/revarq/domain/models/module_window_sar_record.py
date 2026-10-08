"""Linha de ``metricas_modulo_janela``: SAR encolhido e fronteira de um módulo numa janela."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import (
    require_finite,
    require_non_blank,
    require_non_negative,
    require_unit_interval,
)
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId

__all__ = ["ModuleWindowSarRecord"]


@dataclass(frozen=True, slots=True)
class ModuleWindowSarRecord:
    """Uma unidade módulo x janela, a unidade do RQ4.

    ``prs_count`` (``n_prs``) conta os PRs da população principal, com ``pr_arestas`` ``ok``, que
    tocaram o módulo na janela; ``mean_sar`` é a média do SAR principal deles e fica vazia sem
    PR. ``shrunk_sar`` é essa média encolhida (empirical Bayes) e fica vazia sem PR ou quando a
    variância dentro das unidades não é estimável. ``boundary`` e os crescimentos vêm de
    ``modulo_janela`` sem alteração.
    """

    repo_id: RepoId
    module: str
    window: int
    language: Language
    prs_count: int
    mean_sar: float | None
    shrunk_sar: float | None
    boundary: int
    previous_boundary: int | None
    relative_growth: float | None
    absolute_growth: int | None
    growth_per_30_days: float | None

    def __post_init__(self) -> None:
        require_non_blank(self.module, "module")
        if isinstance(self.window, bool) or self.window < 1:
            raise ContractViolation(f"{self.module}@W{self.window}: window must be >= 1")
        require_non_negative(self.prs_count, "prs_count")
        require_non_negative(self.boundary, "boundary")
        if (self.prs_count == 0) != (self.mean_sar is None):
            raise ContractViolation(f"{self.module}@W{self.window}: mean SAR needs PRs, and only")
        if self.shrunk_sar is not None and self.mean_sar is None:
            raise ContractViolation(f"{self.module}@W{self.window}: shrunk SAR needs a mean")
        for name in ("mean_sar", "shrunk_sar"):
            value = getattr(self, name)
            if value is not None:
                require_unit_interval(value, name)
        for name in ("relative_growth", "growth_per_30_days"):
            value = getattr(self, name)
            if value is not None:
                require_finite(value, name)
