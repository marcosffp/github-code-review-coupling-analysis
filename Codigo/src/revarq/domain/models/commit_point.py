"""Um commit identificado pelo SHA e pela data de commit."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.models.sha import Sha
from revarq.domain.models.timestamps import require_aware

__all__ = ["CommitPoint"]


@dataclass(frozen=True, slots=True)
class CommitPoint:
    sha: Sha
    committed_at: datetime

    def __post_init__(self) -> None:
        require_aware(self.committed_at, "committed_at")
