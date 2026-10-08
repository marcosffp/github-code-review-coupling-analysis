"""Configuração tipada da seção ``[study]``: os parâmetros da medição (protocolo v2)."""

import math
from dataclasses import dataclass
from datetime import date

from revarq.domain.errors import ConfigurationError
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid

__all__ = ["StudyConfig"]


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

    def __post_init__(self) -> None:
        for name in ("window_days", "window_count", "diff_local_gate_prs", "large_pr_files"):
            _require_minimum(f"study.{name}", getattr(self, name), 1)
        _require_ratio_max(self.unresolved_ratio_max)
        _require_agreement(self.diff_local_min_agreement)

    def configured_grid(self) -> FixedWindowGrid | None:
        """A grade, ou ``None`` se ``window_end`` não foi configurado (sem erro)."""
        return None if self.window_end is None else self.grid()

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
