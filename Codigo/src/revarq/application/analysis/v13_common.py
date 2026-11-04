"""O que as análises confirmatórias v1.3 (C1 e C2) entregam e o que têm em comum."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from revarq.application.analysis.context import AnalysisContext
from revarq.application.analysis.power_report import Effect, PowerCase, power_row
from revarq.domain.inference.resampling import Reliability
from revarq.domain.models.study_metrics_records import ReliabilityRecord
from revarq.ports.analysis_sink import Cell

__all__ = [
    "CONFIRMATORY_HEADER",
    "SESOI_BETA",
    "Confirmatory",
    "design_effective_n",
    "power_for",
    "reliability_of",
]

SESOI_BETA: Final = 0.10
"""SESOI do modelo linear: |β padronizado| ≥ 0,10 (efeito pequeno por convenção, 7.1)."""

CONFIRMATORY_HEADER = (
    "rq",
    "teste",
    "estimativa",
    "ic95_baixo",
    "ic95_alto",
    "escala",
    "p",
    "p_holm",
    "sesoi_baixo",
    "sesoi_alto",
    "rotulo",
    "n",
    "n_repos",
    "status_modelo",
    "classe",
)


@dataclass(frozen=True, slots=True)
class Confirmatory:
    """O resultado de um teste confirmatório, na escala em que o nulo é 0.

    ``scale`` diz o que é a estimativa (``log_razao_de_chances_por_dp`` ou ``beta_padronizado``).
    ``estimate`` é ``None`` quando o modelo não pôde ser ajustado (``status`` explica); nesse caso
    o teste entra em Holm com ``p = 1`` e o rótulo é "inconclusiva".
    """

    rq: str
    test: str
    scale: str
    status: str
    estimate: float | None
    ci_low: float | None
    ci_high: float | None
    p_value: float | None
    sesoi: tuple[float, float]
    n: int
    n_repos: int
    effect: Effect | None
    cluster_sizes: tuple[int, ...]
    principal: bool = True
    icc: float | None = None
    """ICC(1) do desfecho entre repositórios, medido nos dados (7.1); ``None`` = não medido."""
    prevalence: float | None = None
    """Só na logística (C1): fração de pares com ``churn_entre > 0``."""
    guard_ok: bool = True
    """Guarda de viabilidade da logística (7.1); ``False`` força o rótulo "inconclusiva"."""

    @property
    def usable(self) -> bool:
        return None not in (self.estimate, self.ci_low, self.ci_high, self.p_value)

    @property
    def p_for_holm(self) -> float:
        return 1.0 if self.p_value is None else self.p_value


def reliability_of(record: ReliabilityRecord | None) -> Reliability:
    """A confiabilidade da regra 7.2 no formato que o cálculo do poder já usa."""
    if record is None or record.reliability is None:
        units = 0 if record is None else record.units
        return Reliability("insufficient_units", None, None, units, 0)
    return Reliability("ok", record.icc, record.reliability, record.units, record.units)


def power_for(
    context: AnalysisContext, result: Confirmatory, reliability: Reliability
) -> list[Cell]:
    """A linha de ``poder_v13`` do teste (a mesma conta das análises do protocolo anterior)."""
    case = PowerCase(
        result.rq, result.test, result.status, result.cluster_sizes, result.effect, reliability
    )
    return power_row(context, case)


def design_effective_n(cluster_sizes: Sequence[int], icc: float | None) -> float:
    """``N_eff = n / (1 + (m - 1) * ICC)`` com ``m = Σn²/Σn`` o tamanho médio ponderado dos grupos.

    Nunca fica abaixo do nº de repositórios (ICC = 1) nem acima de ``n`` (ICC = 0). Sem ICC medido
    vale o piso conservador, o nº de repositórios.
    """
    sizes = [size for size in cluster_sizes if size > 0]
    if not sizes:
        return 0.0
    total, groups = sum(sizes), len(sizes)
    if icc is None:
        return float(groups)
    mean_size = sum(size * size for size in sizes) / total
    effective = total / (1 + (mean_size - 1) * min(max(icc, 0.0), 1.0))
    return max(float(groups), min(float(total), effective))
