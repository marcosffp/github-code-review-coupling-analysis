"""SAR min-max com os componentes winsorizados a 1% e 99% (sensibilidade, protocolo 6.4)."""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Self

from revarq.domain.errors import ContractViolation
from revarq.domain.metrics.min_max_normalizer import MinMaxNormalizer
from revarq.domain.metrics.review_activity_scorer import SAR_WEIGHTS, ReviewActivityInputs
from revarq.domain.models.invariants import require_finite

__all__ = ["LOWER_QUANTILE", "UPPER_QUANTILE", "WinsorizedSarScorer", "quantile"]

LOWER_QUANTILE: Final = 0.01
UPPER_QUANTILE: Final = 0.99


def quantile(sorted_values: Sequence[float], q: float) -> float:
    """Quantil ``q`` por interpolação linear, igual ao padrão do ``numpy.quantile``."""
    if not sorted_values:
        raise ContractViolation("cannot take a quantile of an empty sequence")
    if not 0 <= q <= 1:
        raise ContractViolation(f"quantile must be between 0 and 1, got {q}")
    position = q * (len(sorted_values) - 1)
    below = math.floor(position)
    above = min(below + 1, len(sorted_values) - 1)
    fraction = position - below
    return sorted_values[below] + fraction * (sorted_values[above] - sorted_values[below])


@dataclass(frozen=True, slots=True)
class _Column:
    """Limites de corte e normalizador min-max de uma coluna já cortada."""

    low: float
    high: float
    normalizer: MinMaxNormalizer

    @classmethod
    def fit(cls, values: Sequence[float]) -> Self:
        for value in values:
            require_finite(value, "value")
        ordered = sorted(values)
        low = quantile(ordered, LOWER_QUANTILE)
        high = quantile(ordered, UPPER_QUANTILE)
        return cls(low, high, MinMaxNormalizer.fit([min(max(v, low), high) for v in values]))

    def score(self, value: float) -> float:
        return self.normalizer.normalize(min(max(value, self.low), self.high))


@dataclass(frozen=True, slots=True)
class WinsorizedSarScorer:
    """Corta cada componente em p1 e p99 da população e só então aplica o min-max e os pesos."""

    review_density: _Column
    iteration_rate: _Column
    relative_coverage: _Column
    reviewer_count: _Column

    @classmethod
    def fit(cls, rows: Sequence[ReviewActivityInputs]) -> Self:
        if not rows:
            raise ContractViolation("cannot fit the winsorized SAR scorer without rows")
        return cls(
            _Column.fit([row.review_density for row in rows]),
            _Column.fit([row.iteration_rate for row in rows]),
            _Column.fit([row.relative_coverage for row in rows]),
            _Column.fit([float(row.reviewer_count) for row in rows]),
        )

    def score(self, row: ReviewActivityInputs) -> float:
        components = (
            self.review_density.score(row.review_density),
            self.iteration_rate.score(row.iteration_rate),
            self.relative_coverage.score(row.relative_coverage),
            self.reviewer_count.score(float(row.reviewer_count)),
        )
        return sum(w * c for w, c in zip(SAR_WEIGHTS, components, strict=True))
