"""Calendário do estudo (documento v1.3, seção 6.4): 13 janelas de 90 dias e um resto de 41.

O período comum vai de 2023-07-01 a 2026-10-23, inclusive, o que dá o corte
``2026-10-24T00:00:00Z`` (exclusivo). Os intervalos são ``[início, fim)`` em UTC e ancorados no
início, ao contrário da grade antiga (ancorada no fim, ``(início, fim]``).
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Final

from revarq.domain.errors import ContractViolation
from revarq.domain.models.timestamps import require_aware

__all__ = ["STUDY_CALENDAR", "StudyCalendar"]

_ONE_DAY: Final = timedelta(days=1)
_ONE_SECOND: Final = timedelta(seconds=1)


@dataclass(frozen=True, slots=True)
class StudyCalendar:
    """``first_day`` e ``last_day`` (inclusive) delimitam o período; as janelas têm ``days``."""

    first_day: date
    last_day: date
    days: int = 90

    def __post_init__(self) -> None:
        if self.days < 1:
            raise ContractViolation(f"window days must be >= 1, got {self.days}")
        if self.last_day < self.first_day:
            raise ContractViolation("last_day must not precede first_day")
        if self.count < 1:
            raise ContractViolation("the period is shorter than one window")

    @property
    def start(self) -> datetime:
        return datetime.combine(self.first_day, time(), tzinfo=UTC)

    @property
    def cutoff(self) -> datetime:
        """O corte *as-of*: nada com instante igual ou posterior a ele entra em métrica."""
        return datetime.combine(self.last_day + _ONE_DAY, time(), tzinfo=UTC)

    @property
    def period_days(self) -> int:
        return (self.cutoff - self.start).days

    @property
    def count(self) -> int:
        """Janelas inteiras de ``days`` dias que cabem no período (13 no estudo)."""
        return self.period_days // self.days

    @property
    def remainder_days(self) -> int:
        """Dias depois da última janela inteira (41 no estudo), só para sensibilidade."""
        return self.period_days - self.count * self.days

    def windows(self) -> tuple[int, ...]:
        return tuple(range(1, self.count + 1))

    def bounds(self, window: int) -> tuple[datetime, datetime]:
        """``[início, fim)`` da janela ``window`` (de 1 a ``count``)."""
        if isinstance(window, bool) or not 1 <= window <= self.count:
            raise ContractViolation(f"unknown window: {window}")
        step = timedelta(days=self.days)
        return self.start + (window - 1) * step, self.start + window * step

    def remainder_bounds(self) -> tuple[datetime, datetime]:
        """``[fim da última janela, corte)``: o par final do RQ3, só como sensibilidade."""
        return self.start + self.count * timedelta(days=self.days), self.cutoff

    def span(self) -> tuple[datetime, datetime]:
        """O intervalo ``(início, fim]`` da busca de PRs: um segundo antes do início e do corte.

        A busca do GitHub filtra ``(início, fim]``; o período do estudo é ``[início, corte)``, então
        recuar um segundo nos dois extremos dá exatamente o mesmo conjunto de PRs.
        """
        return self.start - _ONE_SECOND, self.cutoff - _ONE_SECOND

    def snapshot_moment(self, index: int) -> datetime:
        """``T_k`` para ``k`` de 0 a ``count`` (14 snapshots S0…S13); ``count + 1`` é o final."""
        if isinstance(index, bool) or not 0 <= index <= self.count + 1:
            raise ContractViolation(f"unknown snapshot: {index}")
        if index == self.count + 1:
            return self.cutoff
        return self.start + index * timedelta(days=self.days)

    def snapshot_moments(self) -> tuple[datetime, ...]:
        """S0 a S13, os snapshots intermediários."""
        return tuple(self.snapshot_moment(index) for index in range(self.count + 1))

    def window_of(self, moment: datetime) -> int | None:
        """A janela inteira que contém ``moment``, ou ``None`` no resto ou fora do período."""
        require_aware(moment, "moment")
        instant = moment.astimezone(UTC)
        if not self.start <= instant < self.cutoff:
            return None
        window = (instant - self.start) // timedelta(days=self.days) + 1
        return window if window <= self.count else None

    def is_observable(self, moment: datetime) -> bool:
        """Semântica *as-of*: só vale o que aconteceu antes do corte."""
        require_aware(moment, "moment")
        return moment.astimezone(UTC) < self.cutoff

    def rq3_pairs(self) -> tuple[tuple[int, int], ...]:
        """Os 13 pares de snapshots ``(S_{k-1}, S_k)`` de 90 dias."""
        return tuple((window - 1, window) for window in self.windows())

    def rq4_pairs(
        self, exposure_valid: Collection[int], growth_defined: Collection[int]
    ) -> tuple[int, ...]:
        """Os ``k`` com par ``(x_k, g_{k+1})`` válido, de 1 a ``count - 1``.

        ``exposure_valid`` são as janelas ``k`` com ``x_k`` válido; ``growth_defined`` são as
        janelas ``k`` cujo ``g_{k+1}`` está definido (``E_k > 0`` e cobertura de parse de pelo
        menos 90% em ``S_k`` e ``S_{k+1}``). Os pares não precisam ser consecutivos. A janela
        ``count`` não tem desfecho no modelo principal.
        """
        usable = set(exposure_valid) & set(growth_defined)
        return tuple(window for window in range(1, self.count) if window in usable)


STUDY_CALENDAR: Final = StudyCalendar(date(2023, 7, 1), date(2026, 10, 23))
