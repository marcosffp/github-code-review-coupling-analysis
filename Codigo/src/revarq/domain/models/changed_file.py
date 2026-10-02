"""Arquivo alterado no PR, com linhas adicionadas e removidas."""

from dataclasses import dataclass

from revarq.domain.models.invariants import require_non_blank, require_non_negative

__all__ = ["ChangedFile"]


@dataclass(frozen=True, slots=True)
class ChangedFile:
    path: str
    additions: int
    deletions: int

    def __post_init__(self) -> None:
        require_non_blank(self.path, "path")
        require_non_negative(self.additions, "additions")
        require_non_negative(self.deletions, "deletions")

    @property
    def changed_lines(self) -> int:
        return self.additions + self.deletions
