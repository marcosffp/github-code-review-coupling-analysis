"""Confiabilidade da exposição da RQ4 (v1.3, 7.2): ICC(1) e a confiabilidade da média da unidade.

Aplicada depois da coleta e antes de qualquer teste das RQs. As unidades são repositório por janela;
o SAR de cada PR é centrado na média do próprio repositório, para a variância entre repositórios
não passar por confiabilidade da janela.
"""

import math
from collections import defaultdict
from collections.abc import Hashable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from statistics import median

from revarq.domain.errors import ContractViolation

__all__ = ["Reliability", "ReliabilityVerdict", "center_by_repository", "reliability"]

_CONFIRMATORY = 0.5
_ATTENUATED = 0.3


class ReliabilityVerdict(StrEnum):
    """O que a confiabilidade manda fazer com a RQ4 (7.2)."""

    CONFIRMATORY = "confirmatoria"
    CONFIRMATORY_ATTENUATED = "confirmatoria_com_atenuacao"
    EXPLORATORY = "exploratoria"


@dataclass(frozen=True, slots=True)
class Reliability:
    """``icc`` é o ICC(1) de uma observação; ``reliability`` é ``R`` para a média de
    ``median_size`` PRs. ``None`` quando não há variação ou unidades para estimar.
    """

    icc: float | None
    median_size: float | None
    reliability: float | None
    units: int
    observations: int

    @property
    def verdict(self) -> ReliabilityVerdict | None:
        if self.reliability is None:
            return None
        if self.reliability >= _CONFIRMATORY:
            return ReliabilityVerdict.CONFIRMATORY
        if self.reliability >= _ATTENUATED:
            return ReliabilityVerdict.CONFIRMATORY_ATTENUATED
        return ReliabilityVerdict.EXPLORATORY


def center_by_repository[K: Hashable](
    values: Sequence[float], repositories: Sequence[K]
) -> list[float]:
    """Subtrai de cada valor a média das observações do próprio repositório."""
    if len(values) != len(repositories):
        raise ContractViolation("values and repositories must have the same length")
    sums: dict[K, list[float]] = defaultdict(list)
    for value, repository in zip(values, repositories, strict=True):
        sums[repository].append(value)
    means = {repository: math.fsum(group) / len(group) for repository, group in sums.items()}
    pairs = zip(values, repositories, strict=True)
    return [value - means[repository] for value, repository in pairs]


def reliability[U: Hashable](values: Sequence[float], units: Sequence[U]) -> Reliability:
    """ICC(1) por ANOVA de uma via (``(QMB - QMD) / (QMB + (n0 - 1) QMD)``, ``n0`` ajustado ao
    desbalanceamento) e ``R = n * ICC / (1 + (n - 1) * ICC)`` com ``n`` a mediana dos tamanhos.

    ICC negativo vira 0 (variância entre unidades não negativa). Menos de duas unidades, ou
    nenhuma com mais de uma observação, não permite estimar: tudo ``None``.
    """
    if len(values) != len(units):
        raise ContractViolation("values and units must have the same length")
    groups: dict[U, list[float]] = defaultdict(list)
    for value, unit in zip(values, units, strict=True):
        groups[unit].append(value)
    total, count = len(values), len(groups)
    if count < 2 or total == count:  # noqa: PLR2004 - duas unidades é o mínimo de uma ANOVA
        return Reliability(None, None, None, count, total)
    grand = math.fsum(values) / total
    between = math.fsum(len(g) * (math.fsum(g) / len(g) - grand) ** 2 for g in groups.values()) / (
        count - 1
    )
    within = math.fsum((v - math.fsum(g) / len(g)) ** 2 for g in groups.values() for v in g) / (
        total - count
    )
    n0 = (total - math.fsum(len(g) ** 2 for g in groups.values()) / total) / (count - 1)
    denominator = between + (n0 - 1) * within
    icc = 0.0 if denominator <= 0 else max(0.0, (between - within) / denominator)
    size = float(median(len(g) for g in groups.values()))
    boosted = size * icc / (1 + (size - 1) * icc)
    return Reliability(icc, size, boosted, count, total)
