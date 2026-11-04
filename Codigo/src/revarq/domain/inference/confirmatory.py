"""Holm e o rótulo das hipóteses confirmatórias C1 e C2 (documento v1.3, 7.1).

Rótulos: Apoiada · Contrária · Nulo informativo · Inconclusiva; nunca "refutada". O efeito vem na
escala em que o nulo é 0 (coeficiente padronizado, ou log da razão de chances), e o SESOI é um
intervalo ``[inferior, superior]`` nessa mesma escala.
"""

import math
from collections.abc import Sequence
from enum import StrEnum
from typing import Final

from revarq.domain.errors import ContractViolation

__all__ = [
    "ALPHA",
    "Verdict",
    "benjamini_hochberg",
    "holm_adjust",
    "log_odds_sesoi",
    "verdict_of",
]

ALPHA: Final = 0.05
_ODDS_UP: Final = 1.20
_ODDS_DOWN: Final = 0.83


class Verdict(StrEnum):
    SUPPORTED = "apoiada"
    CONTRARY = "contraria"
    INFORMATIVE_NULL = "nulo_informativo"
    INCONCLUSIVE = "inconclusiva"


def log_odds_sesoi() -> tuple[float, float]:
    """O SESOI da logística: razão de chances por +1 DP de ≤ 0,83 ou ≥ 1,20, em log."""
    return math.log(_ODDS_DOWN), math.log(_ODDS_UP)


def holm_adjust(p_values: Sequence[float]) -> list[float]:
    """Holm-Bonferroni: p ajustado de cada teste, na ordem de entrada, monótono e limitado a 1."""
    count = len(p_values)
    if any(not 0 <= p <= 1 for p in p_values):
        raise ContractViolation("p values must be within [0, 1]")
    order = sorted(range(count), key=lambda i: p_values[i])
    adjusted = [0.0] * count
    running = 0.0
    for rank, index in enumerate(order):
        running = max(running, min(1.0, (count - rank) * p_values[index]))
        adjusted[index] = running
    return adjusted


def benjamini_hochberg(p_values: Sequence[float]) -> list[float]:
    """Benjamini-Hochberg: q de cada teste (FDR), na ordem de entrada, monótono e limitado a 1."""
    count = len(p_values)
    if any(not 0 <= p <= 1 for p in p_values):
        raise ContractViolation("p values must be within [0, 1]")
    order = sorted(range(count), key=lambda i: p_values[i], reverse=True)
    adjusted = [0.0] * count
    running = 1.0
    for position, index in enumerate(order):
        rank = count - position
        running = min(running, p_values[index] * count / rank)
        adjusted[index] = running
    return adjusted


def verdict_of(  # noqa: PLR0913 - estimativa, IC, p ajustado e SESOI
    estimate: float,
    ci_low: float,
    ci_high: float,
    adjusted_p: float,
    sesoi: tuple[float, float],
    *,
    underpowered: bool = False,
) -> Verdict:
    """Rotula o resultado de um teste confirmatório com efeito esperado negativo.

    - **Apoiada:** significativo (``p`` de Holm < 0,05), negativo e pelo menos do tamanho do SESOI.
    - **Contrária:** significativo, positivo e pelo menos do tamanho do SESOI.
    - **Nulo informativo:** o IC inteiro cabe dentro do SESOI.
    - **Inconclusiva:** o resto, e sempre que o poder não alcança o dobro do SESOI
      (``underpowered``).
    """
    low, high = sesoi
    if low >= 0 or high <= 0:
        raise ContractViolation("the SESOI must straddle zero")
    if underpowered:
        return Verdict.INCONCLUSIVE
    significant = adjusted_p < ALPHA
    if significant and estimate < 0 and estimate <= low:
        return Verdict.SUPPORTED
    if significant and estimate > 0 and estimate >= high:
        return Verdict.CONTRARY
    if ci_low >= low and ci_high <= high:
        return Verdict.INFORMATIVE_NULL
    return Verdict.INCONCLUSIVE
