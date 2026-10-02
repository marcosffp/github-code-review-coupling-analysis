"""C11: módulos suficientes para medir acoplamento entre eles."""

from revarq.domain.criteria._checks import at_least, combine
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.criteria.repository_evidence import RepositoryEvidence

__all__ = ["ModulesCriterion"]


class ModulesCriterion:
    code: str = "C11"

    def __init__(self, thresholds: AcceptanceThresholds) -> None:
        self._thresholds = thresholds

    def evaluate(self, evidence: RepositoryEvidence) -> CriterionResult:
        check = at_least("module_count", evidence.module_count(), self._thresholds.min_modules)
        return combine(self.code, [check])
