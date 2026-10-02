"""Contrato das regras de elegibilidade de PR (1.4)."""

from typing import Protocol

from revarq.domain.models.pull_request import PullRequest

__all__ = ["EligibilityRule"]


class EligibilityRule(Protocol):
    reason: str

    def accepts(self, pr: PullRequest) -> bool: ...
