"""Linha do checkpoint ``progresso_Pn.csv``."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.timestamps import require_aware

__all__ = ["ProgressRecord"]


@dataclass(frozen=True, slots=True)
class ProgressRecord:
    stage: str
    unit: str
    status: ProgressStatus
    updated_at: datetime
    reason: str | None = None

    def __post_init__(self) -> None:
        require_aware(self.updated_at, "updated_at")
