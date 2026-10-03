"""Validação das entradas numéricas dos adapters de estatística."""

from collections.abc import Sequence

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_finite

__all__ = ["require_finite_values", "require_same_length"]


def require_finite_values(values: Sequence[float], name: str) -> None:
    """Rejeita NaN e infinitos: eles nunca devem chegar a uma estatística."""
    for value in values:
        require_finite(value, name)


def require_same_length(first: Sequence[object], second: Sequence[object], names: str) -> None:
    if len(first) != len(second):
        raise ContractViolation(
            f"{names} must have the same length, got {len(first)} and {len(second)}"
        )
