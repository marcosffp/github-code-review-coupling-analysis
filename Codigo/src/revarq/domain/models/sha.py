"""SHA de commit (40 caracteres hexadecimais)."""

import re
from dataclasses import dataclass

from revarq.domain.errors import ContractViolation

__all__ = ["Sha"]

_SHA_PATTERN = re.compile(r"[0-9a-f]{40}")


@dataclass(frozen=True, slots=True)
class Sha:
    value: str

    def __post_init__(self) -> None:
        normalized = self.value.lower()
        if _SHA_PATTERN.fullmatch(normalized) is None:
            raise ContractViolation(f"invalid commit SHA: {self.value!r}")
        object.__setattr__(self, "value", normalized)

    def __str__(self) -> str:
        return self.value
