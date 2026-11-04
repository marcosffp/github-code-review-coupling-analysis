"""Valores [P] do funil v1.3, fixados no congelamento (seções 3.3 e 3.4)."""

from dataclasses import dataclass
from datetime import date

from revarq.domain.errors import ContractViolation

__all__ = ["FunnelV13Thresholds"]


@dataclass(frozen=True, slots=True)
class FunnelV13Thresholds:
    pushed_since: date = date(2023, 7, 1)
    min_age_years: int = 2  # T7: idade mínima na data de referência (corte as-of do estudo)
    min_merged_prs: int = 20  # T6
    clone_gate_merged_prs: int = 30  # gate do ramo local
    min_human_prs_rq1: int = 20  # A1
    min_human_prs_structural: int = 30  # A1 (RQ2 a RQ4)
    min_readable_pr_ratio: float = 0.95  # A3
    min_modules_rq2: int = 8  # S1
    min_modules_rq3_rq4: int = 3
    min_cross_edges_rq3_rq4: int = 10
    min_parsed_ratio: float = 0.90  # S2
    max_unresolved_edge_ratio: float = 0.50
    n_min: int = 10  # A2
    k_min: int = 4

    def __post_init__(self) -> None:
        counts = (
            self.min_merged_prs,
            self.clone_gate_merged_prs,
            self.min_human_prs_rq1,
            self.min_human_prs_structural,
            self.min_modules_rq2,
            self.min_modules_rq3_rq4,
            self.min_cross_edges_rq3_rq4,
            self.n_min,
            self.k_min,
            self.min_age_years,
        )
        if any(isinstance(c, bool) or c < 1 for c in counts):
            raise ContractViolation("funnel counts must be positive integers")
        for name in ("min_readable_pr_ratio", "min_parsed_ratio", "max_unresolved_edge_ratio"):
            if not 0 <= getattr(self, name) <= 1:
                raise ContractViolation(f"{name} must be within [0, 1]")
        if self.min_human_prs_rq1 > self.min_human_prs_structural:
            raise ContractViolation("RQ1 human-PR minimum must not exceed the structural one")
