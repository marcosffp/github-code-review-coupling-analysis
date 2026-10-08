"""Rank percentil de um valor numa amostra, com a média dos ranks nos empates."""

from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Self

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_finite

__all__ = ["PercentileRanker"]

_SINGLE_VALUE_RANK = 0.5


@dataclass(frozen=True, slots=True)
class PercentileRanker:
    """Rank percentil ``(r - 1) / (n - 1)`` de um valor da amostra ajustada.

    ``r`` é o rank de 1 a ``n`` e, em empate, a média dos ranks ocupados (como o ``average`` do
    ``scipy.stats.rankdata``). O menor valor de uma amostra sem empates dá 0 e o maior dá 1; uma
    coluna constante dá 0,5 para todos; uma amostra de um só valor também dá 0,5.
    """

    sorted_values: tuple[float, ...]

    @classmethod
    def fit(cls, values: Sequence[float]) -> Self:
        if not values:
            raise ContractViolation("cannot fit a percentile ranker on an empty sequence")
        for value in values:
            require_finite(value, "value")
        return cls(tuple(sorted(values)))

    def rank(self, value: float) -> float:
        """Rank percentil de ``value``, que precisa estar na amostra ajustada."""
        below = bisect_left(self.sorted_values, value)
        through = bisect_right(self.sorted_values, value)
        if through == below:
            raise ContractViolation(f"value {value} is not in the fitted sample")
        count = len(self.sorted_values)
        if count == 1:
            return _SINGLE_VALUE_RANK
        average_rank = (below + 1 + through) / 2
        return (average_rank - 1) / (count - 1)
