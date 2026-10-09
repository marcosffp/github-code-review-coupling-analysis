"""Resultado imutável de uma regressão com erro padrão agrupado por repositório."""

from dataclasses import dataclass
from typing import Literal

from revarq.domain.models.invariants import require_non_negative

__all__ = ["CoefficientEstimate", "RegressionFit", "RegressionKind", "RegressionStatus"]

RegressionKind = Literal["ols", "logit"]

RegressionStatus = Literal[
    "ok",
    "not_converged",
    "separation",
    "singular",
    "single_cluster",
    "insufficient_data",
]


@dataclass(frozen=True, slots=True)
class CoefficientEstimate:
    """Um coeficiente com os dois erros padrão; ``p_value`` e o IC usam o erro padrão agrupado."""

    name: str
    coefficient: float
    std_error: float
    classic_std_error: float
    ci_low: float
    ci_high: float
    p_value: float


@dataclass(frozen=True, slots=True)
class RegressionFit:
    """Ajuste de OLS ou logística; a falha vem marcada em ``status``, nunca como exceção.

    ``terms`` só é preenchido quando ``status == "ok"``. ``r_squared`` é o R² do OLS ou o
    pseudo-R² de McFadden da logística. ``n_clusters`` é o número de repositórios distintos.
    """

    kind: RegressionKind
    status: RegressionStatus
    terms: tuple[CoefficientEstimate, ...]
    r_squared: float | None
    n: int
    n_clusters: int
    dropped: tuple[str, ...] = ()
    message: str = ""

    def __post_init__(self) -> None:
        require_non_negative(self.n, "n")
        require_non_negative(self.n_clusters, "n_clusters")

    @property
    def ok(self) -> bool:
        return self.status == "ok"

    def term(self, name: str) -> CoefficientEstimate | None:
        return next((term for term in self.terms if term.name == name), None)
