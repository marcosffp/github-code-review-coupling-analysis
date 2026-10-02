"""C3: repositório grande, por estrelas e por total de PRs integrados."""

from revarq.domain.criteria._checks import at_least, combine
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.criteria.repository_evidence import RepositoryEvidence

__all__ = ["LargeRepositoryCriterion"]


class LargeRepositoryCriterion:
    code: str = "C3"

    def __init__(self, thresholds: AcceptanceThresholds) -> None:
        self._thresholds = thresholds

    def evaluate(self, evidence: RepositoryEvidence) -> CriterionResult:
        metadata = evidence.metadata()
        return combine(
            self.code,
            [
                at_least("stars", metadata.stars, self._thresholds.min_stars),
                at_least(
                    "merged_pr_total",
                    metadata.merged_pr_total,
                    self._thresholds.min_merged_prs_total,
                ),
            ],
        )
