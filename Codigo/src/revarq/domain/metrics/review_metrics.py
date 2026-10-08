"""Métricas de revisão por pull request: DR, TI e AR (DR e AR sobre arquivos de produção)."""

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_non_negative

__all__ = ["iteration_rate", "relative_coverage", "review_density"]

_HOURS_PER_DAY = 24


def review_density(comment_count: int, production_files: int) -> float:
    require_non_negative(comment_count, "comment_count")
    _require_production_files(production_files)
    return comment_count / production_files


def iteration_rate(iteration_count: int, merge_time_hours: float) -> float:
    require_non_negative(iteration_count, "iteration_count")
    require_non_negative(merge_time_hours, "merge_time_hours")
    open_days = max(merge_time_hours / _HOURS_PER_DAY, 1.0)
    return iteration_count / open_days


def relative_coverage(discussed_files: int, production_files: int) -> float:
    require_non_negative(discussed_files, "discussed_files")
    _require_production_files(production_files)
    if discussed_files > production_files:
        raise ContractViolation(
            f"discussed_files ({discussed_files}) exceeds production_files ({production_files})"
        )
    return discussed_files / production_files


def _require_production_files(production_files: int) -> None:
    if production_files < 1:
        raise ContractViolation(f"production_files must be >= 1, got {production_files}")
