"""Encolhimento empirical Bayes da média de cada unidade (protocolo 6.4, decisão 4 do Plano 11).

Modelo de efeitos aleatórios de uma via, desbalanceado: ``y_ij = mu + a_i + e_ij`` com
``a_i`` de variância ``tau2`` (entre unidades) e ``e_ij`` de variância ``sigma2`` (dentro).
As variâncias vêm do método dos momentos (ANOVA), sem iteração:

- ``mu``: média de **todas** as observações (cada PR pesa igual), ``N`` observações em ``m``
  unidades não vazias;
- ``sigma2 = SQD / (N - m)``, com ``SQD`` a soma dos quadrados dentro das unidades;
- ``QMB = sum(n_i (ybar_i - mu)^2) / (m - 1)`` e ``n0 = (N - sum(n_i^2) / N) / (m - 1)``;
- ``tau2 = max(0, (QMB - sigma2) / n0)``.

A estimativa de cada unidade é ``mu + B_i (ybar_i - mu)`` com ``B_i = n_i / (n_i + k)`` e
``k = sigma2 / tau2``, isto é, ``B_i = n_i tau2 / (n_i tau2 + sigma2)``.

Casos de borda:

- unidade com 1 observação: tem ``B_i`` como qualquer outra e é puxada para ``mu``;
- ``tau2 = 0`` (nenhuma variância entre unidades além do ruído): ``B_i = 0`` e toda unidade
  recebe ``mu``;
- ``sigma2 = 0`` com ``tau2 > 0`` (ruído nulo): ``B_i = 1`` e ninguém é encolhido;
- só uma unidade não vazia: não há variância entre unidades a estimar, e a estimativa é a
  própria média (que é ``mu``);
- nenhuma unidade com mais de uma observação (``N = m``): ``sigma2`` não é estimável e nenhuma
  unidade recebe estimativa (``None``);
- unidade vazia: sem estimativa (``None``).
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

from revarq.domain.models.invariants import require_finite

__all__ = ["ShrinkageResult", "shrink"]


@dataclass(frozen=True, slots=True)
class ShrinkageResult:
    """Estimativas alinhadas às unidades de entrada, com os componentes que as produziram."""

    estimates: tuple[float | None, ...]
    grand_mean: float | None
    within_variance: float | None
    between_variance: float | None


def shrink(groups: Sequence[Sequence[float]]) -> ShrinkageResult:
    """Média encolhida de cada unidade; ``groups[i]`` são as observações da unidade ``i``."""
    for group in groups:
        for value in group:
            require_finite(value, "value")
    filled = [group for group in groups if group]
    total = sum(len(group) for group in filled)
    if not filled:
        return ShrinkageResult(tuple(None for _ in groups), None, None, None)
    grand_mean = math.fsum(value for group in filled for value in group) / total
    if total == len(filled):
        return ShrinkageResult(tuple(None for _ in groups), grand_mean, None, None)
    within = _within_variance(filled, total)
    if len(filled) == 1:
        return ShrinkageResult(tuple(_mean(g) for g in groups), grand_mean, within, None)
    between = _between_variance(filled, total, grand_mean, within)
    estimates = tuple(_estimate(group, grand_mean, within, between) for group in groups)
    return ShrinkageResult(estimates, grand_mean, within, between)


def _mean(group: Sequence[float]) -> float | None:
    return math.fsum(group) / len(group) if group else None


def _within_variance(filled: Sequence[Sequence[float]], total: int) -> float:
    squares = 0.0
    for group in filled:
        mean = math.fsum(group) / len(group)
        squares += math.fsum((value - mean) ** 2 for value in group)
    return squares / (total - len(filled))


def _between_variance(
    filled: Sequence[Sequence[float]], total: int, grand_mean: float, within: float
) -> float:
    units = len(filled)
    mean_square = math.fsum(
        len(g) * ((math.fsum(g) / len(g)) - grand_mean) ** 2 for g in filled
    ) / (units - 1)
    n0 = (total - math.fsum(len(g) ** 2 for g in filled) / total) / (units - 1)
    return max(0.0, (mean_square - within) / n0)


def _estimate(
    group: Sequence[float], grand_mean: float, within: float, between: float
) -> float | None:
    if not group:
        return None
    weight = _weight(len(group), within, between)
    return grand_mean + weight * (math.fsum(group) / len(group) - grand_mean)


def _weight(count: int, within: float, between: float) -> float:
    if between == 0.0:
        return 0.0
    if within == 0.0:
        return 1.0
    return count * between / (count * between + within)
