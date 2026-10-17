"""Configuração tipada da seção ``[study]``: os parâmetros da medição (protocolo v2)."""

import math
from dataclasses import dataclass
from datetime import date

from revarq.domain.errors import ConfigurationError
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from revarq.domain.rules.pr_windows import PrWindows
from revarq.domain.rules.snapshot_plan import CalendarSnapshotPlan, SnapshotPlan
from revarq.domain.study.calendar import STUDY_CALENDAR, StudyCalendar
from revarq.domain.study.sar_weights import DEFAULT_SAR_WEIGHTS, SarWeights

SNAPSHOT_GRIDS = ("legacy", "calendar")

__all__ = ["SNAPSHOT_GRIDS", "StudyConfig"]


@dataclass(frozen=True, slots=True)
class StudyConfig:
    """Parâmetros da medição. A seção é opcional: sem ela valem os padrões abaixo.

    ``window_end`` não tem padrão: só as etapas que usam a grade de janelas fixas o exigem
    (``grid``), e quem roda apenas o piloto nunca precisa dele. Os cortes marcados como
    [calibrar] no protocolo são propostas a confirmar pelo piloto.
    """

    window_end: date | None = None
    window_days: int = 30
    window_count: int = 24
    unresolved_ratio_max: float = 0.3
    diff_local_gate_prs: int = 100
    diff_local_min_agreement: float = 0.95
    large_pr_files: int = 100
    sar_weights: SarWeights = DEFAULT_SAR_WEIGHTS
    snapshot_grid: str = "legacy"

    def __post_init__(self) -> None:
        for name in ("window_days", "window_count", "diff_local_gate_prs", "large_pr_files"):
            _require_minimum(f"study.{name}", getattr(self, name), 1)
        _require_ratio_max(self.unresolved_ratio_max)
        _require_agreement(self.diff_local_min_agreement)
        if self.snapshot_grid not in SNAPSHOT_GRIDS:
            raise ConfigurationError(
                f"study.snapshot_grid must be one of {', '.join(SNAPSHOT_GRIDS)}"
            )
        if (
            self.snapshot_grid == "calendar"
            and self.window_end is not None
            and self.window_end != STUDY_CALENDAR.last_day
        ):
            # as datas do funil e do calendário são fixas no código (6.4); o arquivo tem de
            # concordar, senão a coleta mediria um período e o hash congelaria outro
            raise ConfigurationError(
                f"study.window_end = {self.window_end} disagrees with the study calendar "
                f"({STUDY_CALENDAR.last_day}); the period of the funnel and of the 13 windows is "
                "fixed in code (document v1.3, 6.4)"
            )

    def configured_grid(self) -> FixedWindowGrid | None:
        """A grade, ou ``None`` se ``window_end`` não foi configurado (sem erro)."""
        return None if self.window_end is None else self.grid()

    def snapshot_plan(self) -> SnapshotPlan:
        """Onde tirar os snapshots: a grade antiga ou os 15 snapshots do calendário v1.3."""
        if self.snapshot_grid == "calendar":
            return CalendarSnapshotPlan()
        return self.grid()

    def collection_windows(self) -> PrWindows | None:
        """As janelas da coleta de PRs: o calendário v1.3 ou a grade antiga (``None`` sem elas)."""
        return STUDY_CALENDAR if self.snapshot_grid == "calendar" else self.configured_grid()

    def pr_windows(self) -> StudyCalendar | None:
        """O calendário que dá a janela dos PRs no modo ``calendar``; ``None`` na grade antiga."""
        return STUDY_CALENDAR if self.snapshot_grid == "calendar" else None

    def configured_snapshot_plan(self) -> SnapshotPlan | None:
        """O plano, ou ``None`` se não há calendário e ``window_end`` não foi configurado."""
        if self.snapshot_grid == "calendar":
            return CalendarSnapshotPlan()
        return self.configured_grid()

    def grid(self) -> FixedWindowGrid:
        """A grade de janelas fixas; erro claro se ``window_end`` não foi configurado."""
        if self.window_end is None:
            raise ConfigurationError(
                "study.window_end is required by this stage: set it (an ISO date, "
                'for example "2024-12-31") in the [study] section of revarq.toml'
            )
        return FixedWindowGrid(self.window_end, self.window_days, self.window_count)


def _require_minimum(key: str, value: int, minimum: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigurationError(f"{key} must be an integer")
    if value < minimum:
        raise ConfigurationError(f"{key} must be at least {minimum}")


def _require_ratio_max(value: float) -> None:
    # a razão não resolvidos/medidas pode passar de 1 (8,6x em theia), então só o sinal importa
    if not math.isfinite(value) or value < 0:
        raise ConfigurationError("study.unresolved_ratio_max must be a finite number >= 0")


def _require_agreement(value: float) -> None:
    if not math.isfinite(value) or not 0 < value <= 1:
        raise ConfigurationError(
            "study.diff_local_min_agreement must be a number above 0 and at most 1"
        )
