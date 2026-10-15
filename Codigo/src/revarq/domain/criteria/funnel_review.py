"""Critérios de cultura de revisão do protocolo (5.3): R1 a R4."""

from revarq.domain.criteria._checks import at_least_ratio, at_most, below_ratio, combine
from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.criteria.funnel_evidence import FunnelEvidence
from revarq.domain.criteria.funnel_thresholds import FunnelThresholds

__all__ = [
    "BotShareFunnelCriterion",
    "CommitsWithoutPullRequestCriterion",
    "HumanReviewShareCriterion",
    "InlineCommentShareCriterion",
]


class HumanReviewShareCriterion:
    """R1: pelo menos ``min_human_review_ratio`` dos PRs de autor humano têm revisão humana."""

    code: str = "R1"

    def __init__(self, thresholds: FunnelThresholds) -> None:
        self._limit = thresholds.min_human_review_ratio

    def evaluate(self, evidence: FunnelEvidence) -> CriterionResult:
        ratio = round(evidence.pr_measures().human_review_ratio, 4)
        return combine(self.code, [at_least_ratio("human_review_ratio", ratio, self._limit)])


class BotShareFunnelCriterion:
    """R2: bots e agentes de IA abaixo de ``max_bot_ratio`` (estrito) dos PRs."""

    code: str = "R2"

    def __init__(self, thresholds: FunnelThresholds) -> None:
        self._limit = thresholds.max_bot_ratio

    def evaluate(self, evidence: FunnelEvidence) -> CriterionResult:
        ratio = round(evidence.pr_measures().bot_ratio, 4)
        return combine(self.code, [below_ratio("bot_ratio", ratio, self._limit)])


class CommitsWithoutPullRequestCriterion:
    """R3 [calibrar]: commits sem PR abaixo de ``max_commits_without_pr_ratio`` (estrito)."""

    code: str = "R3"

    def __init__(self, thresholds: FunnelThresholds) -> None:
        self._limit = thresholds.max_commits_without_pr_ratio

    def evaluate(self, evidence: FunnelEvidence) -> CriterionResult:
        ratio = round(evidence.commit_counts().without_pull_request_ratio, 4)
        return combine(self.code, [below_ratio("commits_without_pr_ratio", ratio, self._limit)])


class InlineCommentShareCriterion:
    """R4 [calibrar]: entre os PRs revisados, a parcela com comentário inline está na faixa."""

    code: str = "R4"

    def __init__(self, thresholds: FunnelThresholds) -> None:
        self._low = thresholds.min_inline_ratio
        self._high = thresholds.max_inline_ratio

    def evaluate(self, evidence: FunnelEvidence) -> CriterionResult:
        ratio = round(evidence.pr_measures().inline_ratio, 4)
        return combine(
            self.code,
            [
                at_least_ratio("inline_ratio", ratio, self._low),
                at_most("inline_ratio", ratio, self._high),
            ],
        )
