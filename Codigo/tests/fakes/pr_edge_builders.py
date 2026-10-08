"""Fábricas das linhas de ``pr_arestas`` para os testes."""

from dataclasses import replace
from typing import Any

from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.models.pr_edge_status import PrEdgeStatus
from revarq.domain.models.repo_id import RepoId

__all__ = ["failed_pr_edge_row", "pr_edge_row", "pr_edge_rows_without_production"]


def pr_edge_row(pr_id: int = 1, full_name: str = "o/r", **overrides: Any) -> PullRequestEdgeRecord:
    """Linha ``ok`` coerente: 3 arestas (2 entre, 1 intra), delta +1, 2 arquivos de produção."""
    default = PullRequestEdgeRecord(
        repo_id=RepoId.from_full_name(full_name),
        pr_id=pr_id,
        status=PrEdgeStatus.OK,
        reason=None,
        churn_total=3,
        churn_between=2,
        churn_within=1,
        boundary_delta=1,
        churn_total_per_file=1.5,
        churn_between_per_file=1.0,
        churn_within_per_file=0.5,
        boundary_delta_per_file=0.5,
        production_files=2,
        touched_modules=("core",),
        creates_or_removes_module=False,
        large=False,
        unresolved=0,
        elapsed_ms=5,
    )
    return replace(default, **overrides)


def failed_pr_edge_row(
    pr_id: int = 1,
    full_name: str = "o/r",
    reason: str | None = "parent commit is missing",
    **kw: Any,
) -> PullRequestEdgeRecord:
    default = PullRequestEdgeRecord(
        repo_id=RepoId.from_full_name(full_name),
        pr_id=pr_id,
        status=PrEdgeStatus.FAILURE,
        reason=reason,
        churn_total=None,
        churn_between=None,
        churn_within=None,
        boundary_delta=None,
        churn_total_per_file=None,
        churn_between_per_file=None,
        churn_within_per_file=None,
        boundary_delta_per_file=None,
        production_files=2,
        touched_modules=("core",),
        creates_or_removes_module=None,
        large=False,
        unresolved=None,
        elapsed_ms=5,
    )
    return replace(default, **kw)


def pr_edge_rows_without_production(
    pr_id: int = 1, full_name: str = "o/r", **overrides: Any
) -> PullRequestEdgeRecord:
    default = PullRequestEdgeRecord(
        repo_id=RepoId.from_full_name(full_name),
        pr_id=pr_id,
        status=PrEdgeStatus.NO_PRODUCTION_FILES,
        reason=None,
        churn_total=0,
        churn_between=0,
        churn_within=0,
        boundary_delta=0,
        churn_total_per_file=None,
        churn_between_per_file=None,
        churn_within_per_file=None,
        boundary_delta_per_file=None,
        production_files=0,
        touched_modules=(),
        creates_or_removes_module=False,
        large=False,
        unresolved=0,
        elapsed_ms=0,
    )
    return replace(default, **overrides)
