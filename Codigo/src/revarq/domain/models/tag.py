"""Tag do repositório com a data do commit apontado."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.models.invariants import require_non_blank
from revarq.domain.models.sha import Sha
from revarq.domain.models.timestamps import require_aware

__all__ = ["Tag"]


@dataclass(frozen=True, slots=True)
class Tag:
    name: str
    commit_sha: Sha
    committed_at: datetime

    def __post_init__(self) -> None:
        require_non_blank(self.name, "name")
        require_aware(self.committed_at, "committed_at")
