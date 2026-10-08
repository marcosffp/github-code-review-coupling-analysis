"""Fábricas das linhas de ``diff_local`` para os testes."""

from dataclasses import replace
from typing import Any

from revarq.domain.models.diff_local_record import DiffLocalRecord, DiffLocalStatus
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.size_band import SizeBand
from revarq.domain.rules.merge_method import MergeMethod

__all__ = ["diff_local_row", "failed_diff_local_row"]


def diff_local_row(pr_id: int = 1, full_name: str = "o/r", **overrides: Any) -> DiffLocalRecord:
    """Linha ``ok`` com concordância total: 2 arestas dos dois lados e a lista de arquivos igual."""
    default = DiffLocalRecord(
        repo_id=RepoId.from_full_name(full_name),
        pr_id=pr_id,
        language=Language.PYTHON,
        fixed_window=3,
        size_band=SizeBand.SMALL,
        merge_method=MergeMethod.SQUASH,
        status=DiffLocalStatus.OK,
        reason=None,
        local_edges=2,
        full_edges=2,
        only_local=0,
        only_full=0,
        agreement=1.0,
        local_churn=2,
        full_churn=2,
        outside_diff_edges=0,
        diff_files=3,
        pr_files=3,
        file_list_matches=True,
    )
    return replace(default, **overrides)


def failed_diff_local_row(
    pr_id: int = 1,
    full_name: str = "o/r",
    reason: str | None = "cannot check out the parent",
    **kw: Any,
) -> DiffLocalRecord:
    default = DiffLocalRecord(
        repo_id=RepoId.from_full_name(full_name),
        pr_id=pr_id,
        language=Language.PYTHON,
        fixed_window=3,
        size_band=SizeBand.SMALL,
        merge_method=MergeMethod.SQUASH,
        status=DiffLocalStatus.FAILURE,
        reason=reason,
        local_edges=None,
        full_edges=None,
        only_local=None,
        only_full=None,
        agreement=None,
        local_churn=None,
        full_churn=None,
        outside_diff_edges=None,
        diff_files=None,
        pr_files=None,
        file_list_matches=None,
    )
    return replace(default, **kw)
