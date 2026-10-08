"""Linguagens de programação incluídas no estudo."""

from enum import StrEnum

__all__ = ["Language"]


class Language(StrEnum):
    TYPESCRIPT = "typescript"
    PYTHON = "python"
