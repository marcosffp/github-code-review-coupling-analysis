"""Score de atividade de revisão (SAR) com normalização min-max (D1).

Uma coluna constante entre os PRs ajustados contribui 0 para todo score,
porque o normalizador devolve 0.0 quando máximo e mínimo coincidem.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Self

from revarq.domain.errors import ContractViolation
from revarq.domain.metrics.min_max_normalizer import MinMaxNormalizer
from revarq.domain.models.invariants import require_non_negative

__all__ = ["SAR_WEIGHTS", "ReviewActivityInputs", "ReviewActivityScorer"]

SAR_WEIGHTS: Final = (0.25, 0.25, 0.25, 0.25)

if not math.isclose(sum(SAR_WEIGHTS), 1.0):
    raise ContractViolation(f"SAR weights must sum to 1, got {sum(SAR_WEIGHTS)}")


@dataclass(frozen=True, slots=True)
class ReviewActivityInputs:
    review_density: float
    iteration_rate: float
    relative_coverage: float
    reviewer_count: int

    def __post_init__(self) -> None:
        require_non_negative(self.reviewer_count, "reviewer_count")


@dataclass(frozen=True, slots=True)
class ReviewActivityScorer:
    review_density: MinMaxNormalizer
    iteration_rate: MinMaxNormalizer
    relative_coverage: MinMaxNormalizer
    reviewer_count: MinMaxNormalizer

    @classmethod
    def fit(cls, rows: Sequence[ReviewActivityInputs]) -> Self:
        if not rows:
            raise ContractViolation("cannot fit review activity scorer without rows")
        return cls(
            MinMaxNormalizer.fit([row.review_density for row in rows]),
            MinMaxNormalizer.fit([row.iteration_rate for row in rows]),
            MinMaxNormalizer.fit([row.relative_coverage for row in rows]),
            MinMaxNormalizer.fit([row.reviewer_count for row in rows]),
        )

    def score(self, row: ReviewActivityInputs) -> float:
        components = (
            self.review_density.normalize(row.review_density),
            self.iteration_rate.normalize(row.iteration_rate),
            self.relative_coverage.normalize(row.relative_coverage),
            self.reviewer_count.normalize(row.reviewer_count),
        )
        return sum(w * c for w, c in zip(SAR_WEIGHTS, components, strict=True))
