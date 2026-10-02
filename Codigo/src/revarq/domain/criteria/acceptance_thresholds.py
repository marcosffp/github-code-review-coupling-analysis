"""Limiares dos critérios de aceitação C1 a C12 (1.3), com os padrões do plano piloto."""

from dataclasses import dataclass, fields

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_non_negative, require_unit_interval

__all__ = ["AcceptanceThresholds"]

_RATIO_FIELDS = frozenset({"min_reviewed_ratio", "max_bot_ratio", "min_merged_at_ratio"})
_AT_LEAST_ONE_FIELDS = frozenset({"active_months", "window_count"})


@dataclass(frozen=True, slots=True)
class AcceptanceThresholds:
    min_stars: int = 1000
    min_merged_prs_total: int = 500
    active_months: int = 6
    min_merged_prs_24m: int = 100
    min_stable_releases: int = 6
    min_distinct_reviewers: int = 5
    min_reviewed_ratio: float = 0.5
    max_bot_ratio: float = 0.5
    min_eligible_prs: int = 20
    min_prs_per_window: int = 2
    min_merged_at_ratio: float = 0.8
    min_modules: int = 5
    window_count: int = 5

    def __post_init__(self) -> None:
        for field in fields(self):
            value = getattr(self, field.name)
            if field.name in _RATIO_FIELDS:
                require_unit_interval(value, field.name)
            else:
                _require_count(value, field.name)
        if self.max_bot_ratio <= 0:
            raise ContractViolation(f"max_bot_ratio must be > 0, got {self.max_bot_ratio}")
        for name in _AT_LEAST_ONE_FIELDS:
            if getattr(self, name) < 1:
                raise ContractViolation(f"{name} must be >= 1, got {getattr(self, name)}")


def _require_count(value: int, field_name: str) -> None:
    if isinstance(value, bool):
        raise ContractViolation(f"{field_name} must be an integer, got bool")
    require_non_negative(value, field_name)
