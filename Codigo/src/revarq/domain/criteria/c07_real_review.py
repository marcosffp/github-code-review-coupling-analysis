"""C7: proporção de PRs com revisão real suficiente."""

from revarq.domain.criteria._checks import at_least_ratio, combine
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.criteria.repository_evidence import RepositoryEvidence

__all__ = ["RealReviewCriterion"]


class RealReviewCriterion:
    code: str = "C7"

    def __init__(self, thresholds: AcceptanceThresholds) -> None:
        self._thresholds = thresholds

    def evaluate(self, evidence: RepositoryEvidence) -> CriterionResult:
        check = at_least_ratio(
            "reviewed_ratio", evidence.reviewed_ratio(), self._thresholds.min_reviewed_ratio
        )
        return combine(self.code, [check])
