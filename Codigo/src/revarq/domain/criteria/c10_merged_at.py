"""C10: proporção de PRs integrados com ``merged_at`` preenchido."""

from revarq.domain.criteria._checks import at_least_ratio, combine
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.criteria.repository_evidence import RepositoryEvidence

__all__ = ["MergedAtCoverageCriterion"]


class MergedAtCoverageCriterion:
    code: str = "C10"

    def __init__(self, thresholds: AcceptanceThresholds) -> None:
        self._thresholds = thresholds

    def evaluate(self, evidence: RepositoryEvidence) -> CriterionResult:
        check = at_least_ratio(
            "merged_at_ratio", evidence.merged_at_ratio(), self._thresholds.min_merged_at_ratio
        )
        return combine(self.code, [check])
