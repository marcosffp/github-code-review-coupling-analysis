"""Poder, n efetivo, confiabilidade split-half e correção de atenuação."""

import math
from collections import Counter
from collections.abc import Sequence
from statistics import NormalDist

import numpy

from revarq.adapters.analysis.numeric_inputs import require_finite_values, require_same_length
from revarq.domain.errors import ContractViolation
from revarq.domain.inference.resampling import Reliability

__all__ = ["PowerAnalysis"]

_MIN_N_FOR_FISHER = 3
_MIN_UNITS_PER_GROUP = 2
_MIN_PRS_PER_UNIT = 2
_NORMAL = NormalDist()


class PowerAnalysis:
    """Implementa ``StatisticalPower`` com fórmulas fechadas e splits aleatórios com semente."""

    def minimum_detectable_rho(
        self, n_effective: float, power: float, alpha: float = 0.05
    ) -> float | None:
        """``tanh((z_{1-alfa/2} + z_poder) / sqrt(n - 3))``, a aproximação de Fisher z bicaudal."""
        if not 0 < power < 1:
            raise ContractViolation(f"power must be in (0, 1), got {power}")
        if not 0 < alpha < 1:
            raise ContractViolation(f"alpha must be in (0, 1), got {alpha}")
        if n_effective <= _MIN_N_FOR_FISHER:
            return None
        z = _NORMAL.inv_cdf(1 - alpha / 2) + _NORMAL.inv_cdf(power)
        return math.tanh(z / math.sqrt(n_effective - _MIN_N_FOR_FISHER))

    def kish_effective_n(self, cluster_sizes: Sequence[int]) -> float:
        """``(Σ n_i)² / Σ n_i²``; repositórios vazios não contam e a lista vazia dá 0."""
        _require_non_negative_sizes(cluster_sizes)
        squares = sum(size * size for size in cluster_sizes)
        return sum(cluster_sizes) ** 2 / squares if squares else 0.0

    def conservative_effective_n(self, cluster_sizes: Sequence[int]) -> int:
        _require_non_negative_sizes(cluster_sizes)
        return sum(1 for size in cluster_sizes if size > 0)

    def split_half_reliability(
        self,
        units: Sequence[Sequence[float]],
        groups: Sequence[str],
        seed: int = 42,
        n_splits: int = 100,
    ) -> Reliability:
        """Média, em ``n_splits`` divisões aleatórias, da correlação entre as meias-médias.

        Cada unidade com pelo menos 2 PRs é dividida ao acaso em duas metades (tamanhos que
        diferem em no máximo 1). As duas meias-médias perdem o centro do repositório (a média
        das duas metades das unidades dele) e a correlação de Pearson é calculada sobre todas
        as unidades juntas: é uma correlação intra-repositório. Repositórios com menos de 2
        unidades elegíveis não entram. A correção de Spearman-Brown é ``2r / (1 + r)``.
        """
        require_same_length(units, groups, "units and groups")
        for unit in units:
            require_finite_values(unit, "units")
        eligible = _eligible_units(units, groups)
        if not eligible or n_splits < 1:
            return Reliability("insufficient_units", None, None, 0, 0)
        values = [numpy.asarray(unit, dtype=float) for unit, _ in eligible]
        codes = numpy.unique([group for _, group in eligible], return_inverse=True)[1]
        rng = numpy.random.default_rng(seed)
        correlations = [_split_correlation(values, codes, rng) for _ in range(n_splits)]
        valid = [r for r in correlations if r is not None]
        n_groups = len(set(codes.tolist()))
        if not valid:
            return Reliability("insufficient_units", None, None, len(values), n_groups)
        r = float(numpy.mean(valid))
        return Reliability("ok", r, _spearman_brown(r), len(values), n_groups)

    def attenuation_corrected(self, rho: float, reliability: float) -> float | None:
        """``rho / sqrt(confiabilidade)``: corrige só a atenuação da explicativa (SAR)."""
        if reliability <= 0:
            return None
        return rho / math.sqrt(reliability)

    def ci_excludes(self, ci_low: float, ci_high: float, rho_threshold: float) -> bool:
        """Verdadeiro se ``-limiar < ci_low`` e ``ci_high < limiar``."""
        return ci_low > -rho_threshold and ci_high < rho_threshold


def _require_non_negative_sizes(sizes: Sequence[int]) -> None:
    if any(size < 0 for size in sizes):
        raise ContractViolation("cluster sizes must be non-negative")


def _eligible_units(
    units: Sequence[Sequence[float]], groups: Sequence[str]
) -> list[tuple[Sequence[float], str]]:
    pairs = [
        (unit, group)
        for unit, group in zip(units, groups, strict=True)
        if len(unit) >= _MIN_PRS_PER_UNIT
    ]
    counts = Counter(group for _, group in pairs)
    return [(unit, group) for unit, group in pairs if counts[group] >= _MIN_UNITS_PER_GROUP]


def _split_correlation(
    values: Sequence[numpy.ndarray],
    codes: numpy.ndarray,
    rng: numpy.random.Generator,
) -> float | None:
    first = numpy.empty(len(values))
    second = numpy.empty(len(values))
    for index, unit in enumerate(values):
        order = rng.permutation(len(unit))
        first[index] = unit[order[::2]].mean()
        second[index] = unit[order[1::2]].mean()
    centers = numpy.bincount(codes, weights=(first + second) / 2) / numpy.bincount(codes)
    first, second = first - centers[codes], second - centers[codes]
    if first.std() == 0 or second.std() == 0:
        return None
    return float(numpy.corrcoef(first, second)[0, 1])


def _spearman_brown(r: float) -> float | None:
    return None if r <= -1 else 2 * r / (1 + r)
