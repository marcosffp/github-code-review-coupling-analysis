"""RQ4 (C2), documento v1.3 7.1: a atividade de revisão da janela ``k`` e o crescimento em ``k+1``.

Modelo misto: ``g_{k+1} ~ x_k + log E_k + log(nº PRs)_k + linguagem + (1|repositório)``. A unidade
é o par válido (``x_k`` com ao menos ``n_min`` PRs revisados e ``g_{k+1}`` definido) de um
repositório elegível à RQ4. O crescimento é truncado em p1/p99 dos pares analisáveis.
Sensibilidades: sem truncar, p5/p95, ``log(E_{k+1}/E_k)``, a exposição contemporânea
(``x_{k+1}`` contra ``g_{k+1}``), o controle do crescimento anterior ``g_k`` (a persistência do
crescimento não pode simular efeito) e, em ``rq4_v13_ols_agrupado``, o OLS com erro padrão agrupado
por repositório (a referência quando há menos de 50 repositórios). O efeito é o β padronizado
(``coeficiente * dp(x) / dp(y)``) e vale **dentro do repositório** (o SAR residual é centrado).
"""

import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from revarq.application.analysis.context import AnalysisContext
from revarq.application.analysis.mixed_rows import MODEL_HEADER, mixed_rows
from revarq.application.analysis.power_report import standardized_effect
from revarq.application.analysis.quantiles import clip_to_percentiles
from revarq.application.analysis.regression_rows import REGRESSION_HEADER, regression_rows
from revarq.application.analysis.study_scopes import CLASS_EXPLORATORY, CLASS_PRINCIPAL
from revarq.application.analysis.v13_common import SESOI_BETA, Confirmatory
from revarq.domain.inference.mixed_fit import MixedFit
from revarq.domain.models.study_metrics_records import RepositoryWindowRecord
from revarq.domain.models.study_v13_input import StudyV13Input
from revarq.domain.study.reliability import reliability
from revarq.ports.analysis_sink import AnalysisSink, Cell
from revarq.ports.chart_renderer import ChartRenderer, ScatterSpec

__all__ = ["analyze_rq4_v13"]

_RQ: Final = "rq4"
_TEST: Final = "misto_g_k+1~x_k"
_TERM: Final = "x_k"
_ALTERNATIVE_CLIP: Final = (5.0, 95.0)


@dataclass(frozen=True, slots=True)
class _Pair:
    repo: str
    language: str
    window: int
    exposure: float
    growth: float
    edges: int
    prs: int
    next_exposure: float | None = None
    previous_growth: float | None = None


def analyze_rq4_v13(
    data: StudyV13Input,
    context: AnalysisContext,
    charts: ChartRenderer,
    sink: AnalysisSink,
    *,
    principal: bool = True,
) -> Confirmatory:
    """Grava ``rq4_v13_principal``, ``rq4_v13_secundarias`` e ``rq4_v13_robustez`` e o gráfico
    ``rq4_v13_x_crescimento``; devolve o teste C2.

    ``principal`` é falso quando a confiabilidade (7.2) rebaixa a RQ4 a exploratória: a tabela sai
    com a classe ``exploratoria`` e o teste não entra em Holm como confirmatório.
    """
    pairs = _pairs(data.require_repository_windows())
    label = CLASS_PRINCIPAL if principal else CLASS_EXPLORATORY
    clip = context.settings.growth_clip_percentiles
    fit = _fit(context, pairs, _clipped(pairs, clip))
    sink.table("rq4_v13_principal", MODEL_HEADER, mixed_rows("principal", fit, label))
    secondary = [
        ("sem_truncar", _fit(context, pairs, [p.growth for p in pairs])),
        ("truncado_p5_p95", _fit(context, pairs, _clipped(pairs, _ALTERNATIVE_CLIP))),
        ("log_razao_arestas", _log_ratio_fit(context, pairs)),
        ("exposicao_contemporanea", _contemporaneous(context, pairs, clip)),
        ("controle_crescimento_anterior", _lagged_growth(context, pairs, clip)),
    ]
    sink.table(
        "rq4_v13_secundarias",
        MODEL_HEADER,
        [row for name, item in secondary for row in mixed_rows(name, item, CLASS_EXPLORATORY)],
    )
    sink.table("rq4_v13_robustez", MODEL_HEADER, _robustness(context, pairs, clip))
    sink.table("rq4_v13_ols_agrupado", REGRESSION_HEADER, _clustered_ols(context, pairs, clip))
    charts.render(_scatter(pairs, clip), sink.chart_path("rq4_v13_x_crescimento"))
    return _confirmatory(fit, pairs, clip, principal=principal)


def _pairs(rows: Sequence[RepositoryWindowRecord]) -> list[_Pair]:
    by_key = {(row.repo_id.value, row.window): row for row in rows}

    def neighbour(row: RepositoryWindowRecord, shift: int) -> RepositoryWindowRecord | None:
        return by_key.get((row.repo_id.value, row.window + shift))

    found = [
        _Pair(
            row.repo_id.value,
            row.language.value,
            row.window,
            row.exposure,
            row.growth,
            row.edges,
            row.prs,
            None if (n := neighbour(row, 1)) is None else n.exposure,
            None if (b := neighbour(row, -1)) is None else b.growth,
        )
        for row in rows
        if row.eligible_rq4
        and row.exposure is not None
        and row.growth is not None
        and row.edges
        and row.prs
    ]
    return sorted(found, key=lambda p: (p.repo, p.window))


def _clipped(pairs: Sequence[_Pair], percentiles: tuple[float, float]) -> list[float]:
    return clip_to_percentiles([p.growth for p in pairs], percentiles)


def _predictors(
    pairs: Sequence[_Pair], exposure: Sequence[float], extra: dict[str, list[float]] | None = None
) -> dict[str, list[float] | list[str]]:
    predictors: dict[str, list[float] | list[str]] = {
        _TERM: list(exposure),
        "log_E_k": [math.log(p.edges) for p in pairs],
        "log_n_prs": [math.log(p.prs) for p in pairs],
        "linguagem": [p.language for p in pairs],
    }
    predictors.update(extra or {})
    return predictors


def _fit(
    context: AnalysisContext,
    pairs: Sequence[_Pair],
    response: Sequence[float],
    *,
    exposure: Sequence[float] | None = None,
    extra: dict[str, list[float]] | None = None,
) -> MixedFit:
    if not pairs:
        return MixedFit(
            "insufficient_data",
            "reml",
            (),
            None,
            None,
            None,
            None,
            None,
            None,
            0,
            0,
            0,
            "no valid pair",
        )
    x = [p.exposure for p in pairs] if exposure is None else exposure
    return context.stats.fit_mixed(
        list(response), _predictors(pairs, x, extra), [p.repo for p in pairs]
    )


def _confirmatory(
    fit: MixedFit, pairs: Sequence[_Pair], clip: tuple[float, float], *, principal: bool
) -> Confirmatory:
    sizes: dict[str, int] = defaultdict(int)
    for pair in pairs:
        sizes[pair.repo] += 1
    icc = reliability(_clipped(pairs, clip), [p.repo for p in pairs]).icc if pairs else None
    term = fit.term(_TERM)
    sesoi = (-SESOI_BETA, SESOI_BETA)
    effect = None
    if fit.usable and term is not None:
        effect = standardized_effect(
            term.coefficient,
            (term.ci_low, term.ci_high),
            [p.exposure for p in pairs],
            _clipped(pairs, clip),
        )
    if effect is None or term is None:
        return Confirmatory(
            _RQ, _TEST, "beta_padronizado", fit.status, None, None, None, None, sesoi,
            fit.n, fit.n_groups, None, tuple(sizes.values()), principal, icc,
        )  # fmt: skip
    return Confirmatory(
        _RQ, _TEST, "beta_padronizado", fit.status, effect.rho, effect.ci_low, effect.ci_high,
        term.p_value, sesoi, fit.n, fit.n_groups, effect, tuple(sizes.values()), principal, icc,
    )  # fmt: skip


def _log_ratio_fit(context: AnalysisContext, pairs: Sequence[_Pair]) -> MixedFit:
    """``log(E_{k+1}/E_k)`` = ``log1p(g)``; indefinido quando ``E_{k+1} = 0`` (``g = -1``).

    Esses pares saem só desta sensibilidade (NA, não 0); o modelo principal os mantém.
    """
    subset = [p for p in pairs if p.growth > -1.0]
    return _fit(context, subset, [math.log1p(p.growth) for p in subset])


def _contemporaneous(
    context: AnalysisContext, pairs: Sequence[_Pair], clip: tuple[float, float]
) -> MixedFit:
    """``x_{k+1}`` contra ``g_{k+1}``: a revisão dos PRs que geraram o crescimento."""
    subset = [p for p in pairs if p.next_exposure is not None]
    exposure = [p.next_exposure for p in subset if p.next_exposure is not None]
    return _fit(context, subset, _clipped(subset, clip), exposure=exposure)


def _lagged_growth(
    context: AnalysisContext, pairs: Sequence[_Pair], clip: tuple[float, float]
) -> MixedFit:
    """O modelo principal com ``g_k`` (o crescimento da janela anterior) como controle."""
    subset = [p for p in pairs if p.previous_growth is not None]
    previous = [p.previous_growth for p in subset if p.previous_growth is not None]
    return _fit(context, subset, _clipped(subset, clip), extra={"g_k": previous})


def _clustered_ols(
    context: AnalysisContext, pairs: Sequence[_Pair], clip: tuple[float, float]
) -> list[list[Cell]]:
    """OLS do modelo principal com erro padrão agrupado por repositório (CR1, t com G-1 gl)."""
    if not pairs:
        return []
    fit = context.stats.fit_ols(
        _clipped(pairs, clip),
        _predictors(pairs, [p.exposure for p in pairs]),
        [p.repo for p in pairs],
    )
    return regression_rows("ols_agrupado", fit, CLASS_EXPLORATORY)


def _robustness(
    context: AnalysisContext, pairs: Sequence[_Pair], clip: tuple[float, float]
) -> list[list[Cell]]:
    rows: list[list[Cell]] = []
    for language in sorted({p.language for p in pairs}):
        subset = [p for p in pairs if p.language != language]
        fit = _fit(context, subset, _clipped(subset, clip))
        rows += mixed_rows(f"sem_{language}", fit, CLASS_EXPLORATORY, only_term=_TERM)
    return rows


def _scatter(pairs: Sequence[_Pair], clip: tuple[float, float]) -> ScatterSpec:
    return ScatterSpec(
        title="Exposição x_k e crescimento relativo g_{k+1} das arestas entre módulos",
        x_label="x_k (SAR residual médio da janela)",
        y_label="g_{k+1} (truncado)",
        x=tuple(p.exposure for p in pairs),
        y=tuple(_clipped(pairs, clip)),
        fit_line=True,
    )
