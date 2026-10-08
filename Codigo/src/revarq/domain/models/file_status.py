"""Status de um arquivo alterado no PR (``PatchStatus`` do GitHub, com ``DELETED`` = removed)."""

from enum import StrEnum

__all__ = ["FileStatus"]


class FileStatus(StrEnum):
    ADDED = "added"
    MODIFIED = "modified"
    REMOVED = "removed"
    RENAMED = "renamed"
    COPIED = "copied"
    CHANGED = "changed"
