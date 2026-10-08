"""Arquivo alterado no PR, com linhas adicionadas e removidas."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.file_status import FileStatus
from revarq.domain.models.invariants import require_non_blank, require_non_negative

__all__ = ["ChangedFile"]

_STATUSES_WITH_PREVIOUS_PATH = frozenset({FileStatus.RENAMED, FileStatus.COPIED})


@dataclass(frozen=True, slots=True)
class ChangedFile:
    path: str
    additions: int
    deletions: int
    status: FileStatus | None = None
    previous_path: str | None = None

    def __post_init__(self) -> None:
        require_non_blank(self.path, "path")
        require_non_negative(self.additions, "additions")
        require_non_negative(self.deletions, "deletions")
        if self.previous_path is not None:
            self._require_valid_previous_path(self.previous_path)

    @property
    def changed_lines(self) -> int:
        return self.additions + self.deletions

    def _require_valid_previous_path(self, previous_path: str) -> None:
        require_non_blank(previous_path, "previous_path")
        if self.status not in _STATUSES_WITH_PREVIOUS_PATH:
            raise ContractViolation("previous_path only applies to renamed or copied files")
