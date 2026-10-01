"""Linha de ``metricas_release.csv``."""

from dataclasses import dataclass

from revarq.domain.models.invariants import require_finite, require_unit_interval
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.repo_id import RepoId

__all__ = ["ReleaseMetricsRecord"]


@dataclass(frozen=True, slots=True)
class ReleaseMetricsRecord:
    repo_id: RepoId
    release_index: ReleaseIndex
    asi: float | None
    delta_i_release: float | None
    mean_sar_period: float | None

    def __post_init__(self) -> None:
        self._check_unit_interval_values()
        self._check_delta()

    def _check_unit_interval_values(self) -> None:
        if self.asi is not None:
            require_unit_interval(self.asi, "asi")
        if self.mean_sar_period is not None:
            require_unit_interval(self.mean_sar_period, "mean_sar_period")

    def _check_delta(self) -> None:
        if self.delta_i_release is not None:
            require_finite(self.delta_i_release, "delta_i_release")
