"""C6: revisores humanos distintos suficientes."""

from revarq.domain.criteria._checks import at_least, combine
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.criteria.repository_evidence import RepositoryEvidence

__all__ = ["DistinctReviewersCriterion"]


class DistinctReviewersCriterion:
    code: str = "C6"

    def __init__(self, thresholds: AcceptanceThresholds) -> None:
        self._thresholds = thresholds

    def evaluate(self, evidence: RepositoryEvidence) -> CriterionResult:
        check = at_least(
            "distinct_human_reviewers",
            evidence.distinct_human_reviewers(),
            self._thresholds.min_distinct_reviewers,
        )
        return combine(self.code, [check])
