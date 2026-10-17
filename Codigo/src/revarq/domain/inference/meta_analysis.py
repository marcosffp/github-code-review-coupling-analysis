"""Meta-análise de correlações por repositório (v1.3, 7.1 RQ2): DerSimonian-Laird.

Cada repositório contribui com um ``rho`` de Spearman e o seu ``n``. Os ``rho`` viram z de Fisher
(``atanh``), com variância ``1/(n-3)``; o efeito comum é a média ponderada por ``1/(variância +
tau²)``, com ``tau²`` do método dos momentos de DerSimonian-Laird. ``I²`` mede a heterogeneidade.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

from revarq.domain.errors import ContractViolation

__all__ = ["MetaResult", "pool_correlations"]

_MIN_N = 4  # n - 3 precisa ser positivo
_CLAMP = 0.999999


@dataclass(frozen=True, slots=True)
class MetaResult:
    studies: int
    rho: float
    ci_low: float
    ci_high: float
    p_value: float
    tau2: float
    i2: float


def pool_correlations(rhos: Sequence[float], sizes: Sequence[int]) -> MetaResult | None:
    """O ``rho`` comum de efeitos aleatórios, ou ``None`` com menos de 2 repositórios."""
    if len(rhos) != len(sizes):
        raise ContractViolation("rhos and sizes must have the same length")
    pairs = [(r, n) for r, n in zip(rhos, sizes, strict=True) if n >= _MIN_N]
    count = len(pairs)
    if count < 2:  # noqa: PLR2004 - um só estudo não tem heterogeneidade nem erro padrão
        return None
    z = [math.atanh(max(-_CLAMP, min(_CLAMP, r))) for r, _ in pairs]
    variance = [1 / (n - 3) for _, n in pairs]
    fixed_w = [1 / v for v in variance]
    fixed = math.fsum(w * x for w, x in zip(fixed_w, z, strict=True)) / math.fsum(fixed_w)
    q = math.fsum(w * (x - fixed) ** 2 for w, x in zip(fixed_w, z, strict=True))
    scale = math.fsum(fixed_w) - math.fsum(w * w for w in fixed_w) / math.fsum(fixed_w)
    tau2 = max(0.0, (q - (count - 1)) / scale)
    weights = [1 / (v + tau2) for v in variance]
    pooled = math.fsum(w * x for w, x in zip(weights, z, strict=True)) / math.fsum(weights)
    error = 1 / math.sqrt(math.fsum(weights))
    margin = 1.959964 * error
    p_value = math.erfc(abs(pooled / error) / math.sqrt(2))
    i2 = max(0.0, (q - (count - 1)) / q) if q > 0 else 0.0
    return MetaResult(
        count, math.tanh(pooled), math.tanh(pooled - margin), math.tanh(pooled + margin),
        p_value, tau2, i2,
    )  # fmt: skip
