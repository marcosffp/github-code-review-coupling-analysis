"""Status de uma unidade de trabalho registrada no checkpoint."""

from enum import StrEnum

__all__ = ["ProgressStatus"]


class ProgressStatus(StrEnum):
    OK = "ok"
    FAILURE = "falha"
