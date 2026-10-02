"""Regra: pelo menos um revisor humano diferente do autor (1.4 passo 3)."""

from revarq.domain.models.pull_request import PullRequest
from revarq.domain.review_activity.reviewers import count_human_reviewers
from revarq.domain.rules.bot_detector import BotDetector

__all__ = ["HasHumanReviewer"]


class HasHumanReviewer:
    reason = "no_human_reviewer"

    def __init__(self, bots: BotDetector) -> None:
        self._bots = bots

    def accepts(self, pr: PullRequest) -> bool:
        return count_human_reviewers(pr, self._bots) >= 1
