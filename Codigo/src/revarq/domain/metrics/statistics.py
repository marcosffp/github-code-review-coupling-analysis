"""Estatísticas simples que toleram valores ausentes."""

import math
from collections.abc import Iterable

from revarq.domain.models.invariants import require_finite

__all__ = ["mean_or_none"]


def mean_or_none(values: Iterable[float | None]) -> float | None:
    present = [value for value in values if value is not None]
    if not present:
        return None
    for value in present:
        require_finite(value, "value")
    return math.fsum(present) / len(present)
