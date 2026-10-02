"""Normalização min-max ajustada sobre todos os PRs (D1)."""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Self

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_finite

__all__ = ["MinMaxNormalizer"]

_REL_TOL = 1e-9
_ABS_TOL = 1e-12


@dataclass(frozen=True, slots=True)
class MinMaxNormalizer:
    minimum: float
    maximum: float

    def __post_init__(self) -> None:
        require_finite(self.minimum, "minimum")
        require_finite(self.maximum, "maximum")
        if self.minimum > self.maximum:
            raise ContractViolation(f"minimum {self.minimum} exceeds maximum {self.maximum}")

    @classmethod
    def fit(cls, values: Sequence[float]) -> Self:
        if not values:
            raise ContractViolation("cannot fit a normalizer on an empty sequence")
        for value in values:
            require_finite(value, "value")
        return cls(min(values), max(values))

    def normalize(self, value: float) -> float:
        require_finite(value, "value")
        if _close(value, self.minimum):
            return 0.0
        if _close(value, self.maximum):
            return 1.0 if not _close(self.minimum, self.maximum) else 0.0
        if not self.minimum <= value <= self.maximum:
            raise ContractViolation(
                f"value {value} outside fitted range [{self.minimum}, {self.maximum}]"
            )
        return (value - self.minimum) / (self.maximum - self.minimum)


def _close(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=_REL_TOL, abs_tol=_ABS_TOL)
