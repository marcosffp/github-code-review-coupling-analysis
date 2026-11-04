"""SAR do PR (v1.3, 6.3): média ponderada dos ranks percentis dos quatro fatores.

O rank percentil é ``(r - 1) / (n - 1)``, com a média dos ranks nos empates, ajustado sobre a
**população de ajuste** inteira (todos os PRs de autor humano com ao menos um arquivo de produção
dos repositórios elegíveis). Como cada fator vira rank, a escala deixa de importar; quem pondera a
importância de cada um é ``SarWeights``.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

from revarq.domain.metrics.percentile_rank import PercentileRanker
from revarq.domain.study.pr_activity import PrActivity
from revarq.domain.study.sar_weights import SarWeights

__all__ = ["SarRanks", "sar_ranks", "weighted_sar"]


@dataclass(frozen=True, slots=True)
class SarRanks:
    """Os quatro ranks percentis de um PR (comentários, iterações, abrangência, revisores)."""

    comments: float
    iterations: float
    coverage: float
    reviewers: float

    def as_tuple(self) -> tuple[float, float, float, float]:
        return (self.comments, self.iterations, self.coverage, self.reviewers)


def sar_ranks(population: Sequence[PrActivity]) -> list[SarRanks]:
    """Os ranks de cada PR da população, na ordem de entrada; lista vazia dá lista vazia."""
    if not population:
        return []
    rankers = (
        PercentileRanker.fit([a.comments_per_file for a in population]),
        PercentileRanker.fit([a.iteration_rate for a in population]),
        PercentileRanker.fit([a.coverage for a in population]),
        PercentileRanker.fit([float(a.reviewers) for a in population]),
    )
    return [
        SarRanks(
            rankers[0].rank(a.comments_per_file),
            rankers[1].rank(a.iteration_rate),
            rankers[2].rank(a.coverage),
            rankers[3].rank(float(a.reviewers)),
        )
        for a in population
    ]


def weighted_sar(ranks: SarRanks, weights: SarWeights) -> float:
    """``sum(w_i * rank_i)`` em [0, 1]; ``math.fsum`` e o limite tiram o erro de ponto flutuante."""
    value = math.fsum(w * r for w, r in zip(weights.as_tuple(), ranks.as_tuple(), strict=True))
    return min(1.0, max(0.0, value))
