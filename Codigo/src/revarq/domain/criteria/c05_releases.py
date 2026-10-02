"""C5: releases estáveis suficientes para formar janelas de PRs."""

from revarq.domain.criteria._checks import at_least, combine
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.criteria.repository_evidence import RepositoryEvidence

__all__ = ["StableReleasesCriterion"]


class StableReleasesCriterion:
    code: str = "C5"

    def __init__(self, thresholds: AcceptanceThresholds) -> None:
        self._thresholds = thresholds

    def evaluate(self, evidence: RepositoryEvidence) -> CriterionResult:
        check = at_least(
            "stable_release_count",
            evidence.stable_release_count(),
            self._thresholds.min_stable_releases,
        )
        return combine(self.code, [check])
