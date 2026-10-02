"""C8: participação de bots abaixo do limite (estrito: no limiar, reprova)."""

from revarq.domain.criteria._checks import below_ratio, combine
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.criteria.repository_evidence import RepositoryEvidence

__all__ = ["BotShareCriterion"]


class BotShareCriterion:
    code: str = "C8"

    def __init__(self, thresholds: AcceptanceThresholds) -> None:
        self._thresholds = thresholds

    def evaluate(self, evidence: RepositoryEvidence) -> CriterionResult:
        check = below_ratio("bot_ratio", evidence.bot_ratio(), self._thresholds.max_bot_ratio)
        return combine(self.code, [check])
