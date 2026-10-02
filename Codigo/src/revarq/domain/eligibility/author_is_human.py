"""Regra: o autor do PR não é bot (1.4 passo 2)."""

from revarq.domain.models.pull_request import PullRequest
from revarq.domain.rules.bot_detector import BotDetector

__all__ = ["AuthorIsHuman"]


class AuthorIsHuman:
    reason = "bot_author"

    def __init__(self, bots: BotDetector) -> None:
        self._bots = bots

    def accepts(self, pr: PullRequest) -> bool:
        """Autor ghost (conta removida) é rejeitado."""
        return self._bots.is_human(pr.author)
