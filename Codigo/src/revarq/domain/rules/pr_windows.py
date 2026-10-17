"""O que a coleta de PRs pede a quem define as janelas: o intervalo a buscar e a janela de uma data.

A grade antiga de 30 dias (``FixedWindowGrid``, ``(início, fim]``) e o calendário do documento v1.3
(``StudyCalendar``, 13 janelas ``[início, fim)`` de 90 dias) cumprem o mesmo contrato.
"""

from datetime import datetime
from typing import Protocol

__all__ = ["PrWindows"]


class PrWindows(Protocol):
    def span(self) -> tuple[datetime, datetime]:
        """O intervalo ``(início, fim]`` que a busca de PRs cobre."""
        ...

    def window_of(self, moment: datetime) -> int | None:
        """A janela que contém ``moment``, ou ``None`` fora delas."""
        ...
