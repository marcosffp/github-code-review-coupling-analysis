"""Parâmetros da análise estatística (seção ``[analysis]`` do ``revarq.toml``)."""

import math
from dataclasses import dataclass

from revarq.domain.errors import ContractViolation

__all__ = ["AnalysisSettings"]

_PAIR = 2
_HUNDRED = 100


@dataclass(frozen=True, slots=True)
class AnalysisSettings:
    """Cortes e tamanhos das análises do protocolo; os padrões são os do protocolo.

    ``bootstrap_replicates``: reamostragens do bootstrap de repositórios (2.000).
    ``reliability_min``: corte do gate G8 para a confiabilidade split-half do SAR (0,5).
    ``mde_target``: corte do gate G10 para o rho mínimo detectável conservador (0,15).
    ``min_prs_per_unit``: mínimo de PRs por unidade módulo x janela no RQ4 (3).
    ``growth_clip_percentiles``: percentis (p1 e p99) em que o crescimento relativo é limitado.
    Os cortes marcados [calibrar] no protocolo são propostas a confirmar pelo piloto.
    """

    bootstrap_replicates: int = 2000
    reliability_min: float = 0.5
    mde_target: float = 0.15
    min_prs_per_unit: int = 3
    growth_clip_percentiles: tuple[float, float] = (1.0, 99.0)

    def __post_init__(self) -> None:
        if isinstance(self.bootstrap_replicates, bool) or self.bootstrap_replicates < 1:
            raise ContractViolation(
                "analysis.bootstrap_replicates must be an integer of at least 1"
            )
        if not math.isfinite(self.reliability_min) or not 0 < self.reliability_min <= 1:
            raise ContractViolation(
                "analysis.reliability_min must be a number above 0 and at most 1"
            )
        if not math.isfinite(self.mde_target) or not 0 < self.mde_target < 1:
            raise ContractViolation("analysis.mde_target must be a number between 0 and 1")
        if isinstance(self.min_prs_per_unit, bool) or self.min_prs_per_unit < 1:
            raise ContractViolation("analysis.min_prs_per_unit must be an integer of at least 1")
        self._require_valid_clip()

    def _require_valid_clip(self) -> None:
        bounds = self.growth_clip_percentiles
        valid = len(bounds) == _PAIR and all(math.isfinite(value) for value in bounds)
        if not valid or not 0 <= bounds[0] < bounds[1] <= _HUNDRED:
            raise ContractViolation(
                "analysis.growth_clip_percentiles must be two increasing numbers between 0 and 100"
            )
