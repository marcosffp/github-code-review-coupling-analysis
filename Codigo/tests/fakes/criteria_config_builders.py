"""Construtores compartilhados da configuração ``[criteria]`` nos testes."""

from dataclasses import replace

from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds

__all__ = ["CRITERIA_TOML", "build_acceptance_thresholds", "with_criteria_section"]

CRITERIA_TOML = """
[criteria]
min_stars = 1000
min_merged_prs_total = 500
active_months = 6
min_merged_prs_24m = 100
min_stable_releases = 6
min_distinct_reviewers = 5
min_reviewed_ratio = 0.5
max_bot_ratio = 0.5
min_eligible_prs = 20
min_prs_per_window = 2
min_merged_at_ratio = 0.8
min_modules = 5
window_count = 5
"""


def with_criteria_section(toml: str) -> str:
    return toml + CRITERIA_TOML


def build_acceptance_thresholds(**overrides: object) -> AcceptanceThresholds:
    return replace(AcceptanceThresholds(), **overrides)  # type: ignore[arg-type]
