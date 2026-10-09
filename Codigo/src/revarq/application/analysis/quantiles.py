"""Percentil por interpolação linear e limitação (winsorização) de uma série."""

import math
from collections.abc import Sequence

from revarq.domain.errors import ContractViolation

__all__ = ["clip_to_percentiles", "percentile"]


def percentile(values: Sequence[float], q: float) -> float:
    """Percentil ``q`` (0 a 100) por interpolação linear, como ``numpy.percentile``."""
    if not values:
        raise ContractViolation("percentile of an empty series")
    if not 0 <= q <= 100:  # noqa: PLR2004 - percentis vão de 0 a 100
        raise ContractViolation(f"percentile must be between 0 and 100, got {q}")
    ordered = sorted(values)
    position = (len(ordered) - 1) * q / 100
    below, above = math.floor(position), math.ceil(position)
    weight = position - below
    return ordered[below] + (ordered[above] - ordered[below]) * weight


def clip_to_percentiles(values: Sequence[float], bounds: tuple[float, float]) -> list[float]:
    """Limita cada valor ao intervalo entre os percentis ``bounds`` da própria série."""
    if not values:
        return []
    low, high = percentile(values, bounds[0]), percentile(values, bounds[1])
    return [min(max(value, low), high) for value in values]
