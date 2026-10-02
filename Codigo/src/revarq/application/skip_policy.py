"""Estratégias de retomada: pular unidades concluídas ou refazer todas."""

from typing import Protocol

from revarq.domain.models.progress_status import ProgressStatus
from revarq.ports.progress_store import ProgressStore

__all__ = ["SkipCompletedUnits", "SkipNothing", "SkipPolicy"]


class SkipPolicy(Protocol):
    def should_skip(self, stage: str, unit: str) -> bool: ...


class SkipCompletedUnits:
    """Padrão: retoma de onde parou, pulando unidades com status ``ok``."""

    def __init__(self, progress: ProgressStore) -> None:
        self._progress = progress

    def should_skip(self, stage: str, unit: str) -> bool:
        return self._progress.status_of(stage, unit) is ProgressStatus.OK


class SkipNothing:
    """Usada com ``--force``: refaz todas as unidades selecionadas."""

    def should_skip(self, stage: str, unit: str) -> bool:
        return False
