"""Métricas de revisão por pull request: DR, TI e AR."""

from revarq.domain.errors import ContractViolation

__all__ = ["review_density"]


def review_density(comment_count: int, changed_files: int) -> float:
    _require_changed_files(changed_files)
    return comment_count / changed_files


def _require_changed_files(changed_files: int) -> None:
    if changed_files < 1:
        raise ContractViolation(f"changed_files must be >= 1, got {changed_files}")
