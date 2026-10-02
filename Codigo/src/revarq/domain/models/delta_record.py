"""Linha de ``delta_pr_Pn.csv``."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.calculation_status import CalculationStatus
from revarq.domain.models.invariants import require_finite, require_non_negative
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha

__all__ = ["DeltaRecord"]


@dataclass(frozen=True, slots=True)
class DeltaRecord:
    repo_id: RepoId
    pr_id: int
    sha_pre: Sha
    sha_pos: Sha
    status: CalculationStatus
    asi_pre: float | None = None
    asi_pos: float | None = None
    delta_i: float | None = None
    delta_relative: float | None = None

    def __post_init__(self) -> None:
        require_non_negative(self.pr_id, "pr_id")
        self._check_values()
        self._check_status_coupling()

    def _check_values(self) -> None:
        for name in ("asi_pre", "asi_pos", "delta_i"):
            value = getattr(self, name)
            if value is not None:
                require_finite(value, name)
        if self.delta_relative is not None:
            require_non_negative(self.delta_relative, "delta_relative")

    def _check_status_coupling(self) -> None:
        if self.status is not CalculationStatus.OK:
            return
        for name in ("asi_pre", "asi_pos", "delta_i", "delta_relative"):
            if getattr(self, name) is None:
                raise ContractViolation(f"status ok requires {name} to be present")
