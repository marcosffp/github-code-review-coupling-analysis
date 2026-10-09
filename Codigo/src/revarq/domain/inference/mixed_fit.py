"""Resultados imutáveis dos modelos mistos e da comparação linear versus quadrática."""

from dataclasses import dataclass
from typing import Literal

from revarq.domain.models.invariants import require_non_negative

__all__ = [
    "FixedEffect",
    "MixedFit",
    "MixedMethod",
    "MixedStatus",
    "ModelChoice",
    "TrendComparison",
]

MixedMethod = Literal["reml", "ml"]

MixedStatus = Literal[
    "ok",
    "singular",
    "not_converged",
    "rank_deficient",
    "single_group",
    "insufficient_data",
]

ModelChoice = Literal["linear", "quadratic"]

_USABLE: frozenset[str] = frozenset({"ok", "singular"})


@dataclass(frozen=True, slots=True)
class FixedEffect:
    """Efeito fixo com erro padrão, IC de 95% e p de Wald (normal)."""

    name: str
    coefficient: float
    std_error: float
    ci_low: float
    ci_high: float
    p_value: float


@dataclass(frozen=True, slots=True)
class MixedFit:
    """Ajuste de um modelo misto; a falha vem marcada em ``status``, nunca como exceção.

    ``singular`` significa variância aleatória estimada na fronteira (zero): as estimativas
    existem e valem, mas o efeito aleatório não é identificável. ``not_converged``,
    ``rank_deficient``, ``single_group`` e ``insufficient_data`` não trazem estimativas.
    ``aic`` e ``bic`` só existem com ``method == "ml"``.
    ``nested_variance`` é ``None`` sem o nível aninhado.
    """

    status: MixedStatus
    method: MixedMethod
    terms: tuple[FixedEffect, ...]
    group_variance: float | None
    nested_variance: float | None
    residual_variance: float | None
    log_likelihood: float | None
    aic: float | None
    bic: float | None
    n: int
    n_groups: int
    n_nested_groups: int
    message: str = ""

    def __post_init__(self) -> None:
        require_non_negative(self.n, "n")
        require_non_negative(self.n_groups, "n_groups")
        require_non_negative(self.n_nested_groups, "n_nested_groups")

    @property
    def converged(self) -> bool:
        return self.status in _USABLE

    @property
    def singular(self) -> bool:
        return self.status == "singular"

    @property
    def usable(self) -> bool:
        return self.status in _USABLE

    def term(self, name: str) -> FixedEffect | None:
        return next((term for term in self.terms if term.name == name), None)


@dataclass(frozen=True, slots=True)
class TrendComparison:
    """Linear contra quadrático (intercepto aleatório por grupo, ajustados por ML).

    ``lrt_statistic`` é ``2 (logL_quadrático - logL_linear)`` (qui-quadrado, 1 gl). Os campos
    de decisão ficam ``None`` quando algum dos dois ajustes não é utilizável.
    """

    linear: MixedFit
    quadratic: MixedFit
    lrt_statistic: float | None
    lrt_p_value: float | None
    preferred_by_lrt: ModelChoice | None
    preferred_by_aic: ModelChoice | None
    preferred_by_bic: ModelChoice | None

    @property
    def comparable(self) -> bool:
        return self.lrt_statistic is not None
