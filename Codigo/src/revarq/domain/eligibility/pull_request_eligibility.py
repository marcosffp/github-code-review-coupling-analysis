"""Aplica as regras da seção 1.4 em ordem, parando na primeira que rejeita."""

from collections.abc import Sequence

from revarq.domain.eligibility.eligibility_rule import EligibilityRule
from revarq.domain.models.pull_request import PullRequest

__all__ = ["PullRequestEligibility"]


class PullRequestEligibility:
    def __init__(self, rules: Sequence[EligibilityRule]) -> None:
        self._rules = tuple(rules)

    def first_rejection(self, pr: PullRequest) -> str | None:
        """Motivo da primeira regra que rejeita, ou ``None`` se todas aceitam."""
        for rule in self._rules:
            if not rule.accepts(pr):
                return rule.reason
        return None

    def is_eligible(self, pr: PullRequest) -> bool:
        return self.first_rejection(pr) is None
