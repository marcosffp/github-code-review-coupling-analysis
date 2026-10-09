"""Resultados imutáveis do bootstrap de repositórios e da confiabilidade split-half."""

from dataclasses import dataclass
from typing import Literal

from revarq.domain.models.invariants import require_non_negative

__all__ = ["BootstrapStatus", "BootstrapSummary", "Reliability", "ReliabilityStatus"]

BootstrapStatus = Literal["ok", "single_cluster", "unstable"]

ReliabilityStatus = Literal["ok", "insufficient_units"]


@dataclass(frozen=True, slots=True)
class BootstrapSummary:
    """Resumo de um bootstrap de repositórios inteiros (percentis 2,5 e 97,5 e desvio).

    ``estimate`` é a estatística nos dados originais; ``n_valid`` conta as reamostragens em
    que a estatística existiu. ``unstable`` marca menos de metade de reamostragens válidas e
    ``single_cluster`` marca menos de dois repositórios; nos dois casos o resumo vem vazio.
    """

    status: BootstrapStatus
    estimate: float | None
    std: float | None
    ci_low: float | None
    ci_high: float | None
    n_resamples: int
    n_valid: int
    n_clusters: int
    seed: int

    def __post_init__(self) -> None:
        require_non_negative(self.n_resamples, "n_resamples")
        require_non_negative(self.n_valid, "n_valid")
        require_non_negative(self.n_clusters, "n_clusters")

    @property
    def ok(self) -> bool:
        return self.status == "ok"


@dataclass(frozen=True, slots=True)
class Reliability:
    """Confiabilidade split-half dentro do repositório, antes e depois de Spearman-Brown."""

    status: ReliabilityStatus
    split_half_r: float | None
    spearman_brown: float | None
    n_units: int
    n_groups: int

    def __post_init__(self) -> None:
        require_non_negative(self.n_units, "n_units")
        require_non_negative(self.n_groups, "n_groups")

    @property
    def ok(self) -> bool:
        return self.status == "ok"
