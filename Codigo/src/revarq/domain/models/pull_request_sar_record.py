"""Linha da tabela de métricas de revisão por PR da população principal (protocolo 6.4 e 9)."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import (
    require_finite,
    require_non_negative,
    require_unit_interval,
)
from revarq.domain.models.language import Language
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.repo_id import RepoId

__all__ = ["PullRequestSarRecord"]


@dataclass(frozen=True, slots=True)
class PullRequestSarRecord:
    """Componentes do SAR, os três índices e os controles de um PR da população principal.

    ``review_activity_score`` (``sar``) é o SAR principal, média dos ranks percentis de DR, TI,
    AR e NR; ``sar_minmax`` e ``sar_winsor`` são as sensibilidades. ``hours_to_first_review``
    fica vazio sem revisão humana, e ``author_comment_share`` sem nenhum comentário.
    ``sar_residual`` é o resíduo do SAR principal sobre o tamanho, os módulos e o tipo do PR, com
    efeito fixo de repositório; fica vazio no repositório com um só PR da população.
    """

    repo_id: RepoId
    pr_id: int
    language: Language
    fixed_window: int
    review_density: float
    iteration_rate: float
    relative_coverage: float
    reviewer_count: int
    approval_count: int
    changes_requested_count: int
    hours_to_first_review: float | None
    conversation_comment_count: int
    author_comment_share: float | None
    review_activity_score: float
    sar_minmax: float
    sar_winsor: float
    changed_lines: int
    changed_files: int
    touched_module_count: int
    pr_type: PullRequestType
    author_is_bot: bool
    author_is_ai_agent: bool
    had_human_review: bool
    creates_or_removes_module: bool | None
    large: bool
    sar_residual: float | None = None

    def __post_init__(self) -> None:
        require_non_negative(self.pr_id, "pr_id")
        if isinstance(self.fixed_window, bool) or self.fixed_window < 1:
            raise ContractViolation(f"PR {self.pr_id}: fixed_window must be >= 1")
        for name in (
            "review_density",
            "iteration_rate",
            "relative_coverage",
            "reviewer_count",
            "approval_count",
            "changes_requested_count",
            "conversation_comment_count",
            "changed_lines",
            "changed_files",
            "touched_module_count",
        ):
            require_non_negative(getattr(self, name), name)
        self._require_optional_measures()
        for name in ("review_activity_score", "sar_minmax", "sar_winsor"):
            require_unit_interval(getattr(self, name), name)

    def _require_optional_measures(self) -> None:
        if self.hours_to_first_review is not None:
            require_non_negative(self.hours_to_first_review, "hours_to_first_review")
        if self.sar_residual is not None:
            require_finite(self.sar_residual, "sar_residual")
        if self.author_comment_share is not None:
            require_unit_interval(self.author_comment_share, "author_comment_share")
