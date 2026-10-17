"""Linhas das métricas v1.3: do repositório (RQ1), do PR (SAR) e do repositório por janela (RQ4)."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import (
    require_finite,
    require_non_negative,
    require_unit_interval,
)
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId

__all__ = [
    "ModulePairRecord",
    "ModuleTotalRecord",
    "PullRequestActivityRecord",
    "ReliabilityRecord",
    "RepositoryReviewRecord",
    "RepositoryWindowRecord",
]


@dataclass(frozen=True, slots=True)
class RepositoryReviewRecord:
    """DR, TI, AR e NR de um repositório no período inteiro (v1.3, 6.3), e as características.

    Cada métrica indefinida (denominador zero) é ``None`` (``NA``), nunca 0. As características
    da RQ1 são o tamanho (linhas de produção do snapshot final), a idade em anos em 2026-10-24, a
    presença de CI e ``contributors``, que aqui é o nº de **autores humanos de PR** no período (o
    GitHub não entrega o nº de contribuidores à parte). Vazias quando a evidência não existe.
    """

    repo_id: RepoId
    language: Language
    human_prs: int
    reviewed_prs: int
    dr: float | None
    ti_hours: float | None
    ar: float | None
    nr: int
    production_loc: int | None = None
    age_years: float | None = None
    has_ci: bool | None = None
    contributors: int | None = None

    def __post_init__(self) -> None:
        for name in ("human_prs", "reviewed_prs", "nr"):
            require_non_negative(getattr(self, name), name)
        if self.reviewed_prs > self.human_prs:
            raise ContractViolation(f"{self.repo_id}: more reviewed PRs than human PRs")
        if self.dr is not None:
            require_unit_interval(self.dr, "dr")
        if (self.dr is None) != (self.human_prs == 0):
            raise ContractViolation(f"{self.repo_id}: DR is NA exactly when there is no human PR")
        if (self.ti_hours is None) != (self.reviewed_prs == 0):
            raise ContractViolation(f"{self.repo_id}: TI is NA exactly when no PR was reviewed")
        if (self.ar is None) != (self.reviewed_prs == 0):
            raise ContractViolation(f"{self.repo_id}: AR is NA exactly when no PR was reviewed")
        for name in ("ti_hours", "ar"):
            value = getattr(self, name)
            if value is not None:
                require_finite(value, name)
                require_non_negative(value, name)


@dataclass(frozen=True, slots=True)
class PullRequestActivityRecord:
    """Os quatro fatores, os ranks e o SAR de um PR da população de ajuste.

    ``window`` é vazia para o PR do resto do período (41 dias), que entra nos ranks mas não em
    janela. ``sar`` usa os pesos declarados e ``sar_equal`` a média simples (sensibilidade).
    """

    repo_id: RepoId
    pr_id: int
    language: Language
    window: int | None
    production_files: int
    comments_per_file: float
    iteration_rate: float
    coverage: float
    reviewers: int
    valid_reviews: int
    rank_comments: float
    rank_iterations: float
    rank_coverage: float
    rank_reviewers: float
    sar: float
    sar_equal: float
    sar_residual: float | None
    changed_lines: int
    touched_module_count: int

    def __post_init__(self) -> None:
        require_non_negative(self.pr_id, "pr_id")
        if self.window is not None and (isinstance(self.window, bool) or self.window < 1):
            raise ContractViolation(f"PR {self.pr_id}: window must be >= 1")
        if self.production_files < 1:
            raise ContractViolation(f"PR {self.pr_id}: needs at least one production file")
        for name in ("comments_per_file", "iteration_rate", "reviewers", "valid_reviews"):
            require_non_negative(getattr(self, name), name)
        for name in (
            "coverage",
            "rank_comments",
            "rank_iterations",
            "rank_coverage",
            "rank_reviewers",
            "sar",
            "sar_equal",
        ):
            require_unit_interval(getattr(self, name), name)
        if self.sar_residual is not None:
            require_finite(self.sar_residual, "sar_residual")
        if (self.reviewers > 0) and self.valid_reviews == 0:
            raise ContractViolation(f"PR {self.pr_id}: reviewers without a valid review")


@dataclass(frozen=True, slots=True)
class RepositoryWindowRecord:
    """Um repositório numa janela de 90 dias: PRs, revisados, exposição ``x_k`` e crescimento (RQ4).

    ``edges`` é ``E_k``, as arestas entre módulos no snapshot ``S_k`` do fim da janela, e
    ``growth`` é ``g_{k+1} = (E_{k+1} - E_k) / E_k``. Os dois só existem para o repositório que
    chegou à medição dos 14 snapshots (passou nos demais critérios da RQ4) e vazios são ``NA``.
    """

    repo_id: RepoId
    language: Language
    window: int
    prs: int
    reviewed_prs: int
    exposure: float | None
    eligible_rq4: bool
    edges: int | None = None
    growth: float | None = None
    edges_start: int | None = None
    """``E_0``, as arestas entre módulos no ``S_0`` (igual em todas as janelas do repositório); com
    ``edges`` completa os 14 snapshots da RQ2-D."""

    @property
    def valid_pair(self) -> bool:
        """``x_k`` e ``g_{k+1}`` definidos: o par que conta para o A2 e para o modelo da RQ4."""
        return self.exposure is not None and self.growth is not None

    def __post_init__(self) -> None:
        if isinstance(self.window, bool) or self.window < 1:
            raise ContractViolation(f"{self.repo_id}: window must be >= 1")
        if self.edges is not None:
            require_non_negative(self.edges, "edges")
        if self.edges_start is not None:
            require_non_negative(self.edges_start, "edges_start")
        if self.growth is not None:
            require_finite(self.growth, "growth")
        require_non_negative(self.prs, "prs")
        require_non_negative(self.reviewed_prs, "reviewed_prs")
        if self.reviewed_prs > self.prs:
            raise ContractViolation(f"{self.repo_id}@W{self.window}: more reviewed than PRs")
        if self.exposure is not None:
            require_finite(self.exposure, "exposure")


@dataclass(frozen=True, slots=True)
class ReliabilityRecord:
    """Confiabilidade da exposição da RQ4 (7.2); uma linha por escopo (``rq4``)."""

    scope: str
    units: int
    observations: int
    icc: float | None
    median_size: float | None
    reliability: float | None
    verdict: str | None

    def __post_init__(self) -> None:
        require_non_negative(self.units, "units")
        require_non_negative(self.observations, "observations")
        if (self.reliability is None) != (self.verdict is None):
            raise ContractViolation("reliability and verdict are NA together")


@dataclass(frozen=True, slots=True)
class ModulePairRecord:
    """Um módulo num par de snapshots de 90 dias: a unidade da RQ3.

    ``pair`` é ``k`` de 1 a 13, o par ``(S_{k-1}, S_k)`` e a janela de revisão ``k``; ``14`` é o par
    final de 41 dias ``(S_13, S_14)``, só sensibilidade. ``sar_*`` valem com 3 ou mais PRs que
    tocaram o módulo na janela. ``churn_*`` e ``delta_i`` são ``NA`` com o motivo em ``na_reason``
    (``modulo_ausente`` ou ``snapshot_indisponivel``); ``churn_added`` é a metade de
    ``churn_between`` que cria arestas (secundário da RQ3); ``delta_i`` também quando ``I`` não
    está definido em um dos snapshots (``Ca + Ce = 0``).
    """

    repo_id: RepoId
    language: Language
    module: str
    pair: int
    prs: int
    sar_mean: float | None
    sar_shrunk: float | None
    sar_residual: float | None
    files_before: int | None
    churn_between: int | None
    churn_total: int | None
    instability_before: float | None
    instability_after: float | None
    na_reason: str | None
    churn_added: int | None = None

    @property
    def delta_i(self) -> float | None:
        if self.instability_before is None or self.instability_after is None:
            return None
        return self.instability_after - self.instability_before

    def __post_init__(self) -> None:
        if isinstance(self.pair, bool) or self.pair < 1:
            raise ContractViolation(f"{self.module}: pair must be >= 1")
        require_non_negative(self.prs, "prs")
        for name in ("sar_mean", "sar_shrunk"):
            value = getattr(self, name)
            if value is not None:
                require_unit_interval(value, name)
        for name in ("files_before", "churn_between", "churn_total", "churn_added"):
            value = getattr(self, name)
            if value is not None:
                require_non_negative(value, name)
        for name in ("instability_before", "instability_after"):
            value = getattr(self, name)
            if value is not None:
                require_unit_interval(value, name)
        if (self.na_reason is None) != (self.churn_between is not None):
            raise ContractViolation(f"{self.module}@{self.pair}: churn is NA exactly with a reason")


@dataclass(frozen=True, slots=True)
class ModuleTotalRecord:
    """Um módulo no período inteiro e no snapshot final: a unidade da RQ2.

    ``sar_mean`` e ``sar_shrunk`` acumulam os PRs de todo o período (1.211 dias) que tocam o
    módulo e valem com 3 ou mais; ``instability`` e ``boundary`` (``b``) são os do snapshot final,
    vazios se ele não vale ou o módulo não tem arquivo nele.
    """

    repo_id: RepoId
    language: Language
    module: str
    prs: int
    sar_mean: float | None
    sar_shrunk: float | None
    instability: float | None
    boundary: int | None
    files: int | None

    def __post_init__(self) -> None:
        require_non_negative(self.prs, "prs")
        for name in ("sar_mean", "sar_shrunk", "instability"):
            value = getattr(self, name)
            if value is not None:
                require_unit_interval(value, name)
        for name in ("boundary", "files"):
            value = getattr(self, name)
            if value is not None:
                require_non_negative(value, name)
