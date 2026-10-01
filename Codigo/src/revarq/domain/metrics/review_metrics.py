"""Métricas de revisão por pull request: DR, TI e AR."""

from revarq.domain.errors import ContractViolation

__all__ = ["iteration_rate", "review_density"]

_HOURS_PER_DAY = 24


def review_density(comment_count: int, changed_files: int) -> float:
    _require_changed_files(changed_files)
    return comment_count / changed_files


def iteration_rate(iteration_count: int, merge_time_hours: float) -> float:
    open_days = max(merge_time_hours / _HOURS_PER_DAY, 1.0)
    return iteration_count / open_days


def _require_changed_files(changed_files: int) -> None:
    if changed_files < 1:
        raise ContractViolation(f"changed_files must be >= 1, got {changed_files}")
