"""Métricas diretas de revisão de um PR, reunidas num único valor."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_non_negative
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.review_activity.comments import count_comments
from revarq.domain.review_activity.discussed_files import count_discussed_files
from revarq.domain.review_activity.iterations import count_iterations
from revarq.domain.review_activity.production_files import count_production_files
from revarq.domain.review_activity.reviewers import count_human_reviewers
from revarq.domain.review_activity.size import count_changed_lines
from revarq.domain.review_activity.timing import merge_time_hours
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.production_files import ProductionFileClassifier

__all__ = ["ReviewActivity", "measure_review_activity"]


@dataclass(frozen=True, slots=True)
class ReviewActivity:
    reviewer_count: int
    comment_count: int
    iteration_count: int
    merge_time_hours: float
    changed_files: int
    production_files: int
    discussed_files: int
    changed_lines: int

    def __post_init__(self) -> None:
        for name, value in _numeric_fields(self).items():
            require_non_negative(value, name)
        if self.production_files > self.changed_files:
            raise ContractViolation("production_files exceeds changed_files")
        if self.discussed_files > self.production_files:
            raise ContractViolation("discussed_files exceeds production_files")


def _numeric_fields(activity: ReviewActivity) -> dict[str, float]:
    return {
        "reviewer_count": activity.reviewer_count,
        "comment_count": activity.comment_count,
        "iteration_count": activity.iteration_count,
        "merge_time_hours": activity.merge_time_hours,
        "changed_files": activity.changed_files,
        "production_files": activity.production_files,
        "discussed_files": activity.discussed_files,
        "changed_lines": activity.changed_lines,
    }


def _require_unique_paths(pr: PullRequest) -> None:
    paths = [file.path for file in pr.files]
    if len(set(paths)) != len(paths):
        raise ContractViolation(f"PR {pr.number}: duplicate file path among changed files")


def measure_review_activity(
    pr: PullRequest, bots: BotDetector, classifier: ProductionFileClassifier
) -> ReviewActivity:
    _require_unique_paths(pr)
    return ReviewActivity(
        reviewer_count=count_human_reviewers(pr, bots),
        comment_count=count_comments(pr, bots),
        iteration_count=count_iterations(pr, bots),
        merge_time_hours=merge_time_hours(pr),
        changed_files=len(pr.files),
        production_files=count_production_files(pr, classifier),
        discussed_files=count_discussed_files(pr, bots, classifier),
        changed_lines=count_changed_lines(pr),
    )
