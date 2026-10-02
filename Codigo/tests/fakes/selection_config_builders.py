"""Construtores compartilhados da configuração ``[selection]`` nos testes."""

from dataclasses import replace

from revarq.config.selection_config import SelectionConfig

__all__ = ["SELECTION_TOML", "build_selection_config", "with_selection_section"]

SELECTION_TOML = """
[selection]
search_limit = 1000
starters_per_language = 20
reserves_per_language = 4
releases_per_repo = 6
prs_per_repo = 20
delta_sample_size = 3
"""


def with_selection_section(toml: str) -> str:
    return toml + SELECTION_TOML


def build_selection_config(**overrides: object) -> SelectionConfig:
    return replace(SelectionConfig(), **overrides)  # type: ignore[arg-type]
