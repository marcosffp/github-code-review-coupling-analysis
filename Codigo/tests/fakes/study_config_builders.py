"""Construtores compartilhados da configuração ``[study]`` nos testes."""

from dataclasses import replace
from datetime import date

from revarq.config.study_config import StudyConfig

__all__ = ["STUDY_TOML", "build_study_config", "with_study_section"]

STUDY_TOML = """
[study]
window_end = "2024-12-31"
"""


def with_study_section(toml: str) -> str:
    return toml + STUDY_TOML


def build_study_config(**overrides: object) -> StudyConfig:
    """Estudo com ``window_end`` em 2024-12-31 e os demais valores padrão."""
    return replace(StudyConfig(window_end=date(2024, 12, 31)), **overrides)  # type: ignore[arg-type]
