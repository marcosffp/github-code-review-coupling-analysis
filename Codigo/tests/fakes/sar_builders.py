"""Fábricas das linhas de ``metricas_pr_sar`` e ``metricas_modulo_janela`` para os testes."""

from dataclasses import replace
from typing import Any

from revarq.domain.models.language import Language
from revarq.domain.models.module_window_sar_record import ModuleWindowSarRecord
from revarq.domain.models.pull_request_sar_record import PullRequestSarRecord
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.repo_id import RepoId

__all__ = ["module_window_sar_row", "sar_row"]


def sar_row(pr_id: int = 1, full_name: str = "o/r", **overrides: Any) -> PullRequestSarRecord:
    default = PullRequestSarRecord(
        repo_id=RepoId.from_full_name(full_name),
        pr_id=pr_id,
        language=Language.PYTHON,
        fixed_window=1,
        review_density=0.5,
        iteration_rate=1.0,
        relative_coverage=0.5,
        reviewer_count=1,
        approval_count=1,
        changes_requested_count=0,
        hours_to_first_review=2.5,
        conversation_comment_count=1,
        author_comment_share=0.25,
        review_activity_score=0.5,
        sar_minmax=0.4,
        sar_winsor=0.45,
        changed_lines=10,
        changed_files=2,
        touched_module_count=1,
        pr_type=PullRequestType.FEAT,
        author_is_bot=False,
        author_is_ai_agent=False,
        had_human_review=True,
        creates_or_removes_module=False,
        large=False,
    )
    return replace(default, **overrides)


def module_window_sar_row(
    module: str = "core", window: int = 2, full_name: str = "o/r", **overrides: Any
) -> ModuleWindowSarRecord:
    default = ModuleWindowSarRecord(
        repo_id=RepoId.from_full_name(full_name),
        module=module,
        window=window,
        language=Language.PYTHON,
        prs_count=3,
        mean_sar=0.6,
        shrunk_sar=0.55,
        boundary=3,
        previous_boundary=2,
        relative_growth=0.5,
        absolute_growth=1,
        growth_per_30_days=1.0,
    )
    return replace(default, **overrides)
