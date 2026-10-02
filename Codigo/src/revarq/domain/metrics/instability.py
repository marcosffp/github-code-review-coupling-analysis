"""Instabilidade de Martin: ``I = Ce / (Ca + Ce)``."""

from revarq.domain.errors import ContractViolation

__all__ = ["instability"]


def instability(afferent: int, efferent: int) -> float | None:
    if afferent < 0 or efferent < 0:
        raise ContractViolation(
            f"coupling counts must be non-negative, got Ca={afferent}, Ce={efferent}"
        )
    total = afferent + efferent
    if total == 0:
        return None
    return efferent / total
