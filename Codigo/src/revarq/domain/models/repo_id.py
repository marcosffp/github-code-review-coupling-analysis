"""Identificador de repositório no contrato de dados (``owner__name``)."""

import re
from dataclasses import dataclass
from typing import Self

from revarq.domain.errors import ContractViolation

__all__ = ["RepoId"]

_CONTRACT_SEPARATOR = "__"
_GITHUB_SEPARATOR = "/"
_OWNER_PATTERN = re.compile(r"[a-z0-9-]+")
_NAME_PATTERN = re.compile(r"[a-z0-9._-]+")


@dataclass(frozen=True, slots=True)
class RepoId:
    owner: str
    name: str

    def __post_init__(self) -> None:
        if not self.owner or not self.name:
            raise ContractViolation("repository owner and name must be non-empty")
        object.__setattr__(self, "owner", self.owner.lower())
        object.__setattr__(self, "name", self.name.lower())
        self._require_valid("owner", self.owner, _OWNER_PATTERN)
        self._require_valid("name", self.name, _NAME_PATTERN)

    @classmethod
    def from_full_name(cls, full_name: str) -> Self:
        return cls._split(full_name, _GITHUB_SEPARATOR)

    @classmethod
    def parse(cls, value: str) -> Self:
        return cls._split(value, _CONTRACT_SEPARATOR)

    @property
    def value(self) -> str:
        return f"{self.owner}{_CONTRACT_SEPARATOR}{self.name}"

    @property
    def full_name(self) -> str:
        return f"{self.owner}{_GITHUB_SEPARATOR}{self.name}"

    def __str__(self) -> str:
        return self.value

    def _require_valid(self, field: str, value: str, pattern: re.Pattern[str]) -> None:
        if pattern.fullmatch(value) is None:
            raise ContractViolation(f"invalid repository {field}: {value!r}")

    @classmethod
    def _split(cls, raw: str, separator: str) -> Self:
        owner, found, name = raw.partition(separator)
        if not found:
            raise ContractViolation(f"invalid repository identifier: {raw!r}")
        return cls(owner, name)
