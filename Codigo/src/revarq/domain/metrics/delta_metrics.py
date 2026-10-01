"""Variações de instabilidade: ΔI por PR e entre releases."""

from revarq.domain.errors import ContractViolation

__all__ = ["delta_i", "delta_relative"]


def delta_i(asi_pre: float, asi_pos: float) -> float:
    return asi_pos - asi_pre


def delta_relative(delta: float, touched_module_count: int) -> float:
    if touched_module_count < 1:
        raise ContractViolation(f"touched_module_count must be >= 1, got {touched_module_count}")
    return abs(delta) / touched_module_count
