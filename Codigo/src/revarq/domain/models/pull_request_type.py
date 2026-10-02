"""Tipo de PR (decisão D5)."""

from enum import StrEnum

__all__ = ["PullRequestType"]


class PullRequestType(StrEnum):
    FEAT = "feat"
    FIX = "fix"
    REFACTOR = "refactor"
    CHORE = "chore"
    OTHER = "other"
