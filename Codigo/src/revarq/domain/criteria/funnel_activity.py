"""Critérios de atividade do protocolo (5.2): A1 a A4."""

from typing import Final

from revarq.domain.criteria._checks import Check, at_least, at_most, combine
from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.criteria.funnel_evidence import FunnelEvidence
from revarq.domain.criteria.funnel_thresholds import FunnelThresholds

__all__ = [
    "HistoryLengthCriterion",
    "RecentCommitCriterion",
    "ReviewedVolumeCriterion",
    "WindowPullRequestsCriterion",
]

_DAYS_PER_MONTH: Final = 30.4375


class HistoryLengthCriterion:
    """A1: histórico de pelo menos ``min_history_months`` meses."""

    code: str = "A1"

    def __init__(self, thresholds: FunnelThresholds) -> None:
        self._months = thresholds.min_history_months

    def evaluate(self, evidence: FunnelEvidence) -> CriterionResult:
        created = evidence.metadata().created_at
        if created is None:
            return combine(self.code, [Check(False, "created_at unknown", "unknown")])
        months = round((evidence.now() - created).days / _DAYS_PER_MONTH, 2)
        return combine(self.code, [at_least("history_months", max(months, 0.0), self._months)])


class RecentCommitCriterion:
    """A2: commit nos últimos ``max_inactive_months`` meses."""

    code: str = "A2"

    def __init__(self, thresholds: FunnelThresholds) -> None:
        self._months = thresholds.max_inactive_months

    def evaluate(self, evidence: FunnelEvidence) -> CriterionResult:
        idle = evidence.now() - evidence.metadata().last_commit_at
        months = round(max(idle.days, 0) / _DAYS_PER_MONTH, 2)
        return combine(self.code, [at_most("months_since_last_commit", months, self._months)])


class WindowPullRequestsCriterion:
    """A3: entre ``min_window_prs`` e ``max_window_prs`` PRs integrados na janela de estudo."""

    code: str = "A3"

    def __init__(self, thresholds: FunnelThresholds) -> None:
        self._thresholds = thresholds

    def evaluate(self, evidence: FunnelEvidence) -> CriterionResult:
        count = evidence.window_pr_count()
        return combine(
            self.code,
            [
                at_least("window_prs", count, self._thresholds.min_window_prs),
                at_most("window_prs", count, self._thresholds.max_window_prs),
            ],
        )


class ReviewedVolumeCriterion:
    """A4 [calibrar]: mediana de PRs revisados por janela e fração de janelas fracas."""

    code: str = "A4"

    def __init__(self, thresholds: FunnelThresholds) -> None:
        self._thresholds = thresholds

    def evaluate(self, evidence: FunnelEvidence) -> CriterionResult:
        measures = evidence.pr_measures()
        return combine(
            self.code,
            [
                at_least(
                    "median_reviewed_per_window",
                    measures.median_reviewed_per_window,
                    self._thresholds.min_median_reviewed_per_window,
                ),
                at_most(
                    f"windows_below_{self._thresholds.low_window_prs}_fraction",
                    round(measures.low_window_fraction, 4),
                    self._thresholds.max_low_window_fraction,
                ),
            ],
        )
