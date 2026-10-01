"""Variações de instabilidade: ΔI por PR e entre releases."""

from collections.abc import Sequence
from itertools import pairwise

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_finite

__all__ = ["delta_i", "delta_relative", "release_deltas"]


def delta_i(asi_pre: float, asi_pos: float) -> float:
    require_finite(asi_pre, "asi_pre")
    require_finite(asi_pos, "asi_pos")
    return asi_pos - asi_pre


def delta_relative(delta: float, touched_module_count: int) -> float:
    require_finite(delta, "delta")
    if touched_module_count < 1:
        raise ContractViolation(f"touched_module_count must be >= 1, got {touched_module_count}")
    return abs(delta) / touched_module_count


def release_deltas(asi_by_release: Sequence[float | None]) -> list[float | None]:
    if not asi_by_release:
        return []
    for asi in asi_by_release:
        if asi is not None:
            require_finite(asi, "asi")
    return [None] + [_optional_delta(prev, cur) for prev, cur in pairwise(asi_by_release)]


def _optional_delta(previous: float | None, current: float | None) -> float | None:
    if previous is None or current is None:
        return None
    return delta_i(previous, current)
