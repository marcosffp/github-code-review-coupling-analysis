"""Tabela de mapeamento de tipos de PR (decisão D5)."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from revarq.domain.errors import ContractViolation
from revarq.domain.models.pull_request_type import PullRequestType

__all__ = ["DEFAULT_PR_TYPE_TABLE", "PullRequestTypeTable"]


@dataclass(frozen=True, slots=True)
class PullRequestTypeTable:
    title_prefixes: Mapping[PullRequestType, tuple[str, ...]]
    labels: Mapping[PullRequestType, tuple[str, ...]]

    def __post_init__(self) -> None:
        object.__setattr__(self, "title_prefixes", _normalized(self.title_prefixes, "title prefix"))
        object.__setattr__(self, "labels", _normalized(self.labels, "label"))


def _normalized(
    mapping: Mapping[PullRequestType, tuple[str, ...]], kind: str
) -> Mapping[PullRequestType, tuple[str, ...]]:
    if PullRequestType.OTHER in mapping:
        raise ContractViolation(f"{PullRequestType.OTHER} must not appear in the {kind} table")
    lowered = {pr_type: tuple(term.lower() for term in terms) for pr_type, terms in mapping.items()}
    _require_unique_owner(lowered, kind)
    return MappingProxyType(lowered)


def _require_unique_owner(mapping: Mapping[PullRequestType, tuple[str, ...]], kind: str) -> None:
    owners: dict[str, PullRequestType] = {}
    for pr_type, terms in mapping.items():
        for term in terms:
            owner = owners.setdefault(term, pr_type)
            if owner != pr_type:
                raise ContractViolation(f"{kind} {term!r} belongs to both {owner} and {pr_type}")


_DEFAULT_TERMS: Mapping[PullRequestType, tuple[str, ...]] = {
    PullRequestType.FEAT: ("feat", "feature"),
    PullRequestType.FIX: ("fix", "bugfix", "hotfix", "bug"),
    PullRequestType.REFACTOR: ("refactor", "refactoring", "perf"),
    PullRequestType.CHORE: ("chore", "build", "ci", "deps", "style", "test", "docs"),
}

DEFAULT_PR_TYPE_TABLE = PullRequestTypeTable(
    title_prefixes=_DEFAULT_TERMS,
    labels={
        **_DEFAULT_TERMS,
        PullRequestType.FEAT: (*_DEFAULT_TERMS[PullRequestType.FEAT], "enhancement"),
        PullRequestType.CHORE: (*_DEFAULT_TERMS[PullRequestType.CHORE], "dependencies"),
    },
)
