"""Resultado do cálculo de ΔI de um PR."""

from enum import StrEnum

__all__ = ["CalculationStatus"]


class CalculationStatus(StrEnum):
    OK = "ok"
    FAILURE = "falha"
