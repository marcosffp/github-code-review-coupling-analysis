"""Fecha as análises confirmatórias v1.3: Holm entre C1 e C2, rótulos e poder.

C1 (RQ3) e C2 (RQ4) formam a família confirmatória, corrigida por Holm (7.1). Se a confiabilidade
da exposição (7.2) rebaixa a RQ4 a exploratória, C2 sai da família: Holm passa a um teste e o
resultado da RQ4 não leva rótulo. Antes de rotular, confere o poder: com o efeito mínimo detectável
acima do dobro do SESOI o resultado só pode ser "inconclusiva".
"""

import math
from collections.abc import Sequence
from statistics import NormalDist
from typing import Final

from revarq.application.analysis.context import AnalysisContext
from revarq.application.analysis.power_report import POWER_HEADER
from revarq.application.analysis.study_scopes import CLASS_EXPLORATORY, CLASS_PRINCIPAL
from revarq.application.analysis.v13_common import (
    CONFIRMATORY_HEADER,
    SESOI_BETA,
    Confirmatory,
    design_effective_n,
    power_for,
    reliability_of,
)
from revarq.domain.inference.confirmatory import holm_adjust, verdict_of
from revarq.domain.models.study_v13_input import StudyV13Input
from revarq.domain.study.reliability import ReliabilityVerdict
from revarq.ports.analysis_sink import AnalysisSink, Cell

__all__ = ["rq4_is_confirmatory", "write_confirmatory"]

_POWER_LEVEL: Final = 0.8
_UNDERPOWERED_FACTOR: Final = 2
_Z_ALPHA: Final = NormalDist().inv_cdf(0.975)
_Z_POWER: Final = NormalDist().inv_cdf(_POWER_LEVEL)


def rq4_is_confirmatory(data: StudyV13Input) -> bool:
    """A regra 7.2: confirmatória com ``R >= 0,3``; sem confiabilidade estimável, exploratória."""
    record = data.rq4_reliability()
    if record is None or record.verdict is None:
        return False
    return record.verdict != ReliabilityVerdict.EXPLORATORY.value


def write_confirmatory(
    data: StudyV13Input,
    context: AnalysisContext,
    results: Sequence[Confirmatory],
    sink: AnalysisSink,
) -> None:
    """Grava ``confirmatorias_v13`` (Holm e rótulos) e ``poder_v13``."""
    family = [r for r in results if r.principal]
    adjusted = dict(
        zip((r.rq for r in family), holm_adjust([r.p_for_holm for r in family]), strict=True)
    )
    rows = [_row(context, result, adjusted.get(result.rq)) for result in results]
    sink.table("confirmatorias_v13", CONFIRMATORY_HEADER, rows)
    reliability = reliability_of(data.rq4_reliability())
    sink.table(
        "poder_v13", POWER_HEADER, [power_for(context, result, reliability) for result in results]
    )


def _row(context: AnalysisContext, result: Confirmatory, adjusted_p: float | None) -> list[Cell]:
    low, high = result.sesoi
    label: str | None = None
    if result.principal and result.usable and adjusted_p is not None and result.guard_ok:
        assert result.estimate is not None
        assert result.ci_low is not None
        assert result.ci_high is not None
        label = verdict_of(
            result.estimate,
            result.ci_low,
            result.ci_high,
            adjusted_p,
            result.sesoi,
            underpowered=_underpowered(context, result),
        ).value
    elif result.principal:
        label = "inconclusiva"
    return [
        result.rq,
        result.test,
        result.estimate,
        result.ci_low,
        result.ci_high,
        result.scale,
        result.p_value,
        adjusted_p,
        low,
        high,
        label,
        result.n,
        result.n_repos,
        result.status,
        CLASS_PRINCIPAL if result.principal else CLASS_EXPLORATORY,
    ]


def _underpowered(context: AnalysisContext, result: Confirmatory) -> bool:
    """O efeito mínimo detectável (80%) acima do dobro do SESOI, com o n efetivo do delineamento.

    ``N_eff = n / (1 + (m - 1) ICC)`` (nunca abaixo do nº de repositórios). C2 compara o rho
    mínimo detectável com ``2 x SESOI_BETA``. C1 compara o log da razão de chances por DP mínimo
    detectável, ``(z_a + z_p) / sqrt(N_eff p (1 - p))``, com o dobro do SESOI da logística.
    """
    sizes = list(result.cluster_sizes)
    if not sizes:
        return True
    n_eff = design_effective_n(sizes, result.icc)
    if result.scale == "log_razao_de_chances_por_dp":
        p = result.prevalence
        if p is None or not 0 < p < 1:
            return True
        mde = (_Z_ALPHA + _Z_POWER) / math.sqrt(n_eff * p * (1 - p))
        return mde > _UNDERPOWERED_FACTOR * abs(result.sesoi[1])
    mde_rho = context.stats.minimum_detectable_rho(n_eff, _POWER_LEVEL)
    return mde_rho is None or mde_rho > _UNDERPOWERED_FACTOR * SESOI_BETA
