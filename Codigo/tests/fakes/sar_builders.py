"""Fábricas das linhas de ``metricas_pr_sar`` e ``metricas_modulo_janela`` para os testes."""

from dataclasses import replace
from typing import Any

from revarq.domain.models.language import Language
from revarq.domain.models.pull_request_sar_record import PullRequestSarRecord
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.repo_id import RepoId

__all__ = ["sar_row"]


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
