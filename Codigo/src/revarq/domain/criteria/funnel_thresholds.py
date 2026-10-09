"""Limiares do funil do protocolo (5.1 a 5.4), com as propostas do protocolo como padrão."""

import math
from dataclasses import dataclass, fields

from revarq.domain.errors import ContractViolation

__all__ = ["DEFAULT_EXCLUDED_WORDS", "FunnelThresholds"]

DEFAULT_EXCLUDED_WORDS: tuple[str, ...] = (
    "awesome",
    "list",
    "lists",
    "docs",
    "documentation",
    "dataset",
    "datasets",
    "tutorial",
    "tutorials",
    "template",
    "templates",
    "boilerplate",
    "cookbook",
    "cheatsheet",
)

_RATIO_FIELDS = frozenset(
    {
        "min_primary_language_share",
        "max_vendored_ratio",
        "max_low_window_fraction",
        "min_human_review_ratio",
        "max_bot_ratio",
        "max_commits_without_pr_ratio",
        "min_inline_ratio",
        "max_inline_ratio",
        "min_conforming_merge_ratio",
    }
)


@dataclass(frozen=True, slots=True)
class FunnelThresholds:
    """Os cortes marcados [calibrar] no protocolo são propostas a confirmar pelo piloto."""

    min_primary_language_share: float = 0.70
    max_vendored_ratio: float = 0.30
    excluded_words: tuple[str, ...] = DEFAULT_EXCLUDED_WORDS
    min_history_months: int = 36
    max_inactive_months: int = 6
    min_window_prs: int = 1000
    max_window_prs: int = 8000
    min_median_reviewed_per_window: float = 20.0  # [calibrar]
    low_window_prs: int = 8  # [calibrar]
    max_low_window_fraction: float = 0.10  # [calibrar]
    min_human_review_ratio: float = 0.60
    max_bot_ratio: float = 0.20
    max_commits_without_pr_ratio: float = 0.30  # [calibrar]
    min_inline_ratio: float = 0.20  # [calibrar]
    max_inline_ratio: float = 0.80  # [calibrar]
    min_conforming_merge_ratio: float = 0.80

    def __post_init__(self) -> None:
        object.__setattr__(self, "excluded_words", tuple(w.lower() for w in self.excluded_words))
        for field in fields(self):
            value = getattr(self, field.name)
            if field.name in _RATIO_FIELDS:
                _require_ratio(field.name, value)
            elif field.name != "excluded_words":
                _require_count(field.name, value)
        if self.min_window_prs > self.max_window_prs:
            raise ContractViolation("min_window_prs must not exceed max_window_prs")
        if self.min_inline_ratio > self.max_inline_ratio:
            raise ContractViolation("min_inline_ratio must not exceed max_inline_ratio")


def _require_ratio(name: str, value: float) -> None:
    if isinstance(value, bool) or not math.isfinite(value) or not 0 <= value <= 1:
        raise ContractViolation(f"{name} must be a number within [0, 1], got {value}")


def _require_count(name: str, value: float) -> None:
    if isinstance(value, bool) or not math.isfinite(value) or value < 0:
        raise ContractViolation(f"{name} must be a non-negative number, got {value}")
