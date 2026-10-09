"""SAR principal (protocolo 6.4): média dos ranks percentis dos quatro componentes."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Self

from revarq.domain.errors import ContractViolation
from revarq.domain.metrics.percentile_rank import PercentileRanker
from revarq.domain.metrics.review_activity_scorer import ReviewActivityInputs

__all__ = ["RankSarScorer"]


@dataclass(frozen=True, slots=True)
class RankSarScorer:
    """SAR por ranks: média simples dos ranks percentis de DR, TI, AR e NR.

    Ao contrário do min-max (``ReviewActivityScorer``), que as caudas pesadas esmagam, o rank
    não depende da escala. Ajustado sobre a população principal inteira, sem separar linguagem.
    O PR sem nenhuma revisão (NR = 0 e AR = 0) entra na população e ocupa os menores ranks.
    """

    review_density: PercentileRanker
    iteration_rate: PercentileRanker
    relative_coverage: PercentileRanker
    reviewer_count: PercentileRanker

    @classmethod
    def fit(cls, rows: Sequence[ReviewActivityInputs]) -> Self:
        if not rows:
            raise ContractViolation("cannot fit the rank SAR scorer without rows")
        return cls(
            PercentileRanker.fit([row.review_density for row in rows]),
            PercentileRanker.fit([row.iteration_rate for row in rows]),
            PercentileRanker.fit([row.relative_coverage for row in rows]),
            PercentileRanker.fit([row.reviewer_count for row in rows]),
        )

    def score(self, row: ReviewActivityInputs) -> float:
        ranks = (
            self.review_density.rank(row.review_density),
            self.iteration_rate.rank(row.iteration_rate),
            self.relative_coverage.rank(row.relative_coverage),
            self.reviewer_count.rank(row.reviewer_count),
        )
        return sum(ranks) / len(ranks)
