"""Linguagens de programação incluídas no estudo."""

from enum import StrEnum

__all__ = ["Language"]


class Language(StrEnum):
    JAVA = "java"
    TYPESCRIPT = "typescript"
    PYTHON = "python"
