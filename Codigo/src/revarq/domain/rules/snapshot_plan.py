"""Plano dos snapshots de código: em que instante cada um é tirado.

A grade antiga de 30 dias (``FixedWindowGrid``) e o calendário do documento v1.3 respondem à mesma
pergunta: ``windows()`` e ``snapshot_moment(janela)``. No calendário, a janela ``w`` do snapshot é
``S_{w-1}``: ``S_0`` a ``S_13`` são os 14 intermediários (``T_k = 2023-07-01 + 90 k`` dias) e
``S_14`` o final, no corte ``2026-10-24T00:00Z``.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

from revarq.domain.errors import ContractViolation
from revarq.domain.study.calendar import STUDY_CALENDAR, StudyCalendar

__all__ = ["CalendarSnapshotPlan", "SnapshotPlan"]

_STRICTLY_BEFORE = timedelta(seconds=1)


class SnapshotPlan(Protocol):
    def windows(self) -> tuple[int, ...]: ...

    def snapshot_moment(self, window: int) -> datetime:
        """O último commit com data ``<=`` a este instante é o snapshot."""
        ...


@dataclass(frozen=True, slots=True)
class CalendarSnapshotPlan:
    """Os 15 snapshots do calendário v1.3: ``S_k`` é o último commit estritamente antes de ``T_k``.

    A fonte de commits devolve o commit "até" o instante, então o instante é um segundo antes de
    ``T_k`` (as datas de commit têm resolução de segundo).
    """

    calendar: StudyCalendar = STUDY_CALENDAR

    def windows(self) -> tuple[int, ...]:
        return tuple(range(1, self.calendar.count + 3))

    def snapshot_moment(self, window: int) -> datetime:
        if isinstance(window, bool) or window not in self.windows():
            raise ContractViolation(f"unknown snapshot window: {window}")
        return self.calendar.snapshot_moment(window - 1) - _STRICTLY_BEFORE

    def index_of(self, window: int) -> int:
        """O índice ``k`` de ``S_k`` da janela de snapshot ``window``."""
        return window - 1
