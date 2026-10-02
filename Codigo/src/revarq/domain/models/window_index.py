"""Janela de PRs ``Ww``: de ``R(w-1)`` (exclusivo) até ``R(w)`` (inclusivo)."""

import re
from dataclasses import dataclass
from typing import Self

from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_index import ReleaseIndex

__all__ = ["WindowIndex"]

_LABEL_PATTERN = re.compile(r"W([1-9][0-9]*)")


@dataclass(frozen=True, slots=True, order=True)
class WindowIndex:
    number: int

    def __post_init__(self) -> None:
        if self.number < 1:
            raise ContractViolation(f"window number must be >= 1, got {self.number}")

    @classmethod
    def parse(cls, label: str) -> Self:
        match = _LABEL_PATTERN.fullmatch(label)
        if match is None:
            raise ContractViolation(f"invalid window index: {label!r}")
        return cls(int(match.group(1)))

    @classmethod
    def closing_at(cls, release: ReleaseIndex) -> Self:
        return cls(release.position)

    @property
    def label(self) -> str:
        return f"W{self.number}"

    @property
    def opening_release(self) -> ReleaseIndex:
        return ReleaseIndex(self.number - 1)

    @property
    def closing_release(self) -> ReleaseIndex:
        return ReleaseIndex(self.number)

    def __str__(self) -> str:
        return self.label
