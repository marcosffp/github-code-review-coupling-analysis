"""Índice de release estável (``R0`` é a mais antiga)."""

import re
from dataclasses import dataclass
from typing import Self

from revarq.domain.errors import ContractViolation

__all__ = ["ReleaseIndex"]

_LABEL_PATTERN = re.compile(r"R(0|[1-9][0-9]*)")


@dataclass(frozen=True, slots=True, order=True)
class ReleaseIndex:
    position: int

    def __post_init__(self) -> None:
        if self.position < 0:
            raise ContractViolation(f"release position must be >= 0, got {self.position}")

    @classmethod
    def parse(cls, label: str) -> Self:
        match = _LABEL_PATTERN.fullmatch(label)
        if match is None:
            raise ContractViolation(f"invalid release index: {label!r}")
        return cls(int(match.group(1)))

    @property
    def label(self) -> str:
        return f"R{self.position}"

    def previous(self) -> Self:
        if self.position == 0:
            raise ContractViolation("R0 has no previous release")
        return type(self)(self.position - 1)

    def __str__(self) -> str:
        return self.label
