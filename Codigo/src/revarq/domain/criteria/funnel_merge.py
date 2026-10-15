"""Critério do método de merge do protocolo (5.4): M1."""

from revarq.domain.criteria._checks import at_least_ratio, combine
from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.criteria.funnel_evidence import FunnelEvidence
from revarq.domain.criteria.funnel_thresholds import FunnelThresholds

__all__ = ["MergeMethodCriterion"]


class MergeMethodCriterion:
    """M1: PRs por merge commit ou squash inferidos somam ao menos o mínimo.

    O ``rebase`` não é inferível pelos dados baratos (``unknown``); o limite sobre o conjunto
    ``merge + squash`` equivale a aceitar até ``1 - mínimo`` de PRs ``unknown``. A comparação
    ``git diff`` contra a lista de arquivos fica na checagem por candidato.
    """

    code: str = "M1"

    def __init__(self, thresholds: FunnelThresholds) -> None:
        self._limit = thresholds.min_conforming_merge_ratio

    def evaluate(self, evidence: FunnelEvidence) -> CriterionResult:
        ratio = round(evidence.pr_measures().conforming_merge_ratio, 4)
        return combine(self.code, [at_least_ratio("merge_or_squash_ratio", ratio, self._limit)])
