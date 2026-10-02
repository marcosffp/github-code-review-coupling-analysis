"""Porta do checkpoint de unidades de trabalho."""

from typing import Protocol

from revarq.domain.models.progress_status import ProgressStatus

__all__ = ["ProgressStore"]


class ProgressStore(Protocol):
    def status_of(self, stage: str, unit: str) -> ProgressStatus | None:
        """Status registrado da unidade, ou ``None`` se ela nunca rodou."""
        ...

    def mark(
        self, stage: str, unit: str, status: ProgressStatus, reason: str | None = None
    ) -> None: ...
