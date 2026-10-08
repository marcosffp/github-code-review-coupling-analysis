"""Invariantes numéricas reutilizadas pelos registros do contrato."""

import math
from typing import Final

from revarq.domain.errors import ContractViolation

__all__ = [
    "MAX_JOBS",
    "MIN_JOBS",
    "require_finite",
    "require_jobs",
    "require_non_blank",
    "require_non_negative",
    "require_optional_non_blank",
    "require_relative_path",
    "require_unit_interval",
]

MIN_JOBS: Final = 1
MAX_JOBS: Final = 32
_NON_CANONICAL_SEGMENTS = frozenset({"", ".", ".."})


def require_finite(value: float, field_name: str) -> None:
    if not math.isfinite(value):
        raise ContractViolation(f"{field_name} must be finite, got {value}")


def require_jobs(value: int, field_name: str) -> None:
    """Exige um inteiro de ``MIN_JOBS`` a ``MAX_JOBS``; ``bool`` não vale como número."""
    if isinstance(value, bool) or not isinstance(value, int) or not MIN_JOBS <= value <= MAX_JOBS:
        raise ContractViolation(
            f"{field_name} must be an integer from {MIN_JOBS} to {MAX_JOBS}, got {value!r}"
        )


def require_non_blank(value: str, field_name: str) -> None:
    if value.strip() == "":
        raise ContractViolation(f"{field_name} must be non-blank")


def require_optional_non_blank(value: str | None, field_name: str) -> None:
    """Aceita ``None``; um texto presente não pode ser vazio nem só espaços."""
    if value is not None:
        require_non_blank(value, field_name)


def require_non_negative(value: float, field_name: str) -> None:
    require_finite(value, field_name)
    if value < 0:
        raise ContractViolation(f"{field_name} must be non-negative, got {value}")


def require_relative_path(value: str, field_name: str) -> None:
    """Exige caminho relativo canônico: separado por ``/``, sem segmento vazio, ``.`` ou ``..``."""
    segments = value.split("/")
    if (
        "\\" in value
        or not value.strip()
        or any(segment in _NON_CANONICAL_SEGMENTS for segment in segments)
    ):
        raise ContractViolation(
            f"{field_name} is not canonical (relative, '/'-separated): {value!r}"
        )


def require_unit_interval(value: float, field_name: str) -> None:
    if not 0 <= value <= 1:
        raise ContractViolation(f"{field_name} must be between 0 and 1, got {value}")
