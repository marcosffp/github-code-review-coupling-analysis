"""Linha de ``metricas_pr.csv``."""

from dataclasses import dataclass

from revarq.domain.models.invariants import (
    require_finite,
    require_non_negative,
    require_unit_interval,
)
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.repo_id import RepoId

__all__ = ["PullRequestMetricsRecord"]


@dataclass(frozen=True, slots=True)
class PullRequestMetricsRecord:
    repo_id: RepoId
    pr_id: int
    review_density: float
    iteration_rate: float
    relative_coverage: float
    review_activity_score: float
    changed_lines: int
    modules_ratio: float
    pr_type: PullRequestType
    delta_i: float | None = None
    delta_relative: float | None = None

    def __post_init__(self) -> None:
        require_non_negative(self.pr_id, "pr_id")
        require_non_negative(self.review_density, "review_density")
        require_non_negative(self.iteration_rate, "iteration_rate")
        require_non_negative(self.relative_coverage, "relative_coverage")
        require_non_negative(self.changed_lines, "changed_lines")
        require_non_negative(self.modules_ratio, "modules_ratio")
        require_unit_interval(self.review_activity_score, "review_activity_score")
        if self.delta_i is not None:
            require_finite(self.delta_i, "delta_i")
        if self.delta_relative is not None:
            require_non_negative(self.delta_relative, "delta_relative")
