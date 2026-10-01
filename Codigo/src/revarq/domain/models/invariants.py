"""Invariantes numéricas reutilizadas pelos registros do contrato."""

import math

from revarq.domain.errors import ContractViolation

__all__ = ["require_finite", "require_non_blank", "require_non_negative", "require_unit_interval"]


def require_finite(value: float, field_name: str) -> None:
    if not math.isfinite(value):
        raise ContractViolation(f"{field_name} must be finite, got {value}")


def require_non_blank(value: str, field_name: str) -> None:
    if value.strip() == "":
        raise ContractViolation(f"{field_name} must be non-blank")


def require_non_negative(value: float, field_name: str) -> None:
    require_finite(value, field_name)
    if value < 0:
        raise ContractViolation(f"{field_name} must be non-negative, got {value}")


def require_unit_interval(value: float, field_name: str) -> None:
    if not 0 <= value <= 1:
        raise ContractViolation(f"{field_name} must be between 0 and 1, got {value}")
