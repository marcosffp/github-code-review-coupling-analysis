"""RQ4: SAR encolhido contra o crescimento de fronteira por módulo e janela (protocolo, seção 9)."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from revarq.application.analysis.context import AnalysisContext
from revarq.application.analysis.growth_units import (
    GrowthUnit,
    eligible_units,
    lagged_units,
    sixty_day_units,
    without_largest_growths,
)
from revarq.application.analysis.mixed_rows import MODEL_HEADER, mixed_rows, ols_rows
from revarq.application.analysis.power_report import (
    Effect,
    PowerCase,
    RqReport,
    power_row,
    reliability_report,
    standardized_effect,
)
from revarq.application.analysis.quantiles import clip_to_percentiles
from revarq.application.analysis.study_scopes import CLASS_EXPLORATORY, CLASS_PRINCIPAL
from revarq.application.analysis.units import population_pairs, units_of
from revarq.domain.inference.mixed_fit import MixedFit
from revarq.domain.inference.regression_fit import RegressionFit
from revarq.domain.inference.resampling import BootstrapSummary
from revarq.domain.models.module_window_sar_record import ModuleWindowSarRecord
from revarq.domain.models.study_analysis_input import StudyAnalysisInput
from revarq.ports.analysis_sink import AnalysisSink, Cell
from revarq.ports.chart_renderer import ChartRenderer, ScatterSpec

__all__ = ["analyze_rq4"]

_EXTRA_HEADER = (
    "efeito_padronizado",
    "efeito_ic_baixo",
    "efeito_ic_alto",
    "bootstrap_estimativa_ols",
    "bootstrap_dp",
    "bootstrap_ic_baixo",
    "bootstrap_ic_alto",
    "bootstrap_validas",
    "bootstrap_status",
)
_RQ: Final = "rq4"
_TEST: Final = "misto_crescimento_relativo~sar_encolhido"
_TERM: Final = "sar_encolhido"
_LARGEST_DROPPED: Final = 3
_ALT_MINIMUMS: Final = (2, 5)


@dataclass(frozen=True, slots=True)
class _Analysis:
    """Unidades já escolhidas e o crescimento delas limitado aos percentis."""

    units: tuple[GrowthUnit, ...]
    growth: tuple[float, ...]

    @property
    def sar(self) -> list[float]:
        return [unit.sar for unit in self.units]


def _prepared(context: AnalysisContext, units: Sequence[GrowthUnit]) -> _Analysis:
    clipped = clip_to_percentiles(
        [unit.growth for unit in units], context.settings.growth_clip_percentiles
    )
    return _Analysis(tuple(units), tuple(clipped))


def analyze_rq4(
    data: StudyAnalysisInput,
    context: AnalysisContext,
    charts: ChartRenderer,
    sink: AnalysisSink,
) -> RqReport:
    """Grava ``rq4_principal``, ``rq4_secundarias``, ``rq4_robustez`` e o gráfico
    ``rq4_sar_encolhido_crescimento``; devolve as linhas de poder e de confiabilidade.

    Unidade: módulo x janela de 30 dias (``metricas_modulo_janela``) com pelo menos
    ``min_prs_per_unit`` PRs e crescimento relativo definido. O crescimento é limitado aos
    percentis de ``growth_clip_percentiles`` das próprias unidades analisadas. O teste
    principal é o modelo misto (intercepto aleatório por repositório e por módulo aninhado,
    REML) do crescimento limitado sobre o SAR encolhido; o bootstrap de repositórios usa o OLS
    do mesmo modelo (a cada reamostragem, o corte dos percentis é refeito). Secundárias
    (janelas de 60 dias, mínimo de 2 e de 5 PRs, defasagem de 1 janela, sem os três maiores
    crescimentos) e robustez (OLS com erro padrão agrupado ao lado do clássico, sem cada
    linguagem) são exploratórias. Falha estatística vira uma linha com o ``status``.
    """
    records = data.require_module_windows()
    main = _prepared(context, eligible_units(records, context.settings.min_prs_per_unit))
    main_rows, report = _main(context, main, data)
    sink.table("rq4_principal", (*MODEL_HEADER, *_EXTRA_HEADER), main_rows)
    sink.table("rq4_secundarias", MODEL_HEADER, _secondary_rows(context, records, main))
    sink.table("rq4_robustez", MODEL_HEADER, _robustness_rows(context, main))
    charts.render(_scatter(main), sink.chart_path("rq4_sar_encolhido_crescimento"))
    return report


def _insufficient(analysis: _Analysis, message: str) -> MixedFit:
    repos = {unit.repo_id for unit in analysis.units}
    nested = {(unit.repo_id, unit.module) for unit in analysis.units}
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
        len(analysis.units),
        len(repos),
        len(nested),
        message,
    )


def _fit_mixed(context: AnalysisContext, analysis: _Analysis) -> MixedFit:
    if not analysis.units:
        return _insufficient(analysis, "no module window passes the minimum of pull requests")
    return context.stats.fit_mixed(
        list(analysis.growth),
        {_TERM: analysis.sar},
        [unit.repo_id for unit in analysis.units],
        [unit.module for unit in analysis.units],
    )


def _fit_ols(context: AnalysisContext, units: Sequence[GrowthUnit]) -> RegressionFit:
    """OLS do crescimento limitado (percentis das próprias ``units``) sobre o SAR encolhido."""
    analysis = _prepared(context, units)
    return context.stats.fit_ols(
        list(analysis.growth), {_TERM: analysis.sar}, [unit.repo_id for unit in units]
    )


def _no_extra() -> list[Cell]:
    return [None] * len(_EXTRA_HEADER)


def _main(
    context: AnalysisContext, analysis: _Analysis, data: StudyAnalysisInput
) -> tuple[list[list[Cell]], RqReport]:
    fit = _fit_mixed(context, analysis)
    rows = [[*row, *_no_extra()] for row in mixed_rows("principal", fit, CLASS_PRINCIPAL)]
    effect: Effect | None = None
    term = fit.term(_TERM)
    if fit.usable and term is not None:
        effect = standardized_effect(
            term.coefficient,
            (term.ci_low, term.ci_high),
            analysis.sar,
            list(analysis.growth),
        )
        boot = _bootstrap(context, analysis.units)
        rows = [_with_extras(row, effect, boot) for row in rows]
    return rows, _report(context, analysis, data, fit.status, effect)


def _with_extras(row: list[Cell], effect: Effect | None, boot: BootstrapSummary) -> list[Cell]:
    """Preenche as colunas extras na linha da explicativa; as outras ficam vazias."""
    if row[1] != _TERM:
        return row
    standardized: list[Cell] = (
        [None, None, None] if effect is None else [effect.rho, effect.ci_low, effect.ci_high]
    )
    cells: list[Cell] = [
        boot.estimate,
        boot.std,
        boot.ci_low,
        boot.ci_high,
        boot.n_valid,
        boot.status,
    ]
    return [*row[: -len(_EXTRA_HEADER)], *standardized, *cells]


def _bootstrap(context: AnalysisContext, units: Sequence[GrowthUnit]) -> BootstrapSummary:
    by_repo: dict[str, list[GrowthUnit]] = defaultdict(list)
    for unit in units:
        by_repo[unit.repo_id].append(unit)

    def statistic(rows: Sequence[GrowthUnit]) -> float | None:
        term = _fit_ols(context, rows).term(_TERM)
        return term.coefficient if term is not None else None

    return context.stats.bootstrap_clusters(
        by_repo, statistic, n=context.settings.bootstrap_replicates, seed=context.seed
    )


def _report(
    context: AnalysisContext,
    analysis: _Analysis,
    data: StudyAnalysisInput,
    status: str,
    effect: Effect | None,
) -> RqReport:
    units = units_of(population_pairs(data))
    reliability, reliability_rows = reliability_report(context, units)
    sizes: dict[str, int] = defaultdict(int)
    for unit in analysis.units:
        sizes[unit.repo_id] += 1
    case = PowerCase(_RQ, _TEST, status, tuple(sizes.values()), effect, reliability)
    return RqReport((power_row(context, case),), tuple(reliability_rows))


def _secondary_rows(
    context: AnalysisContext, records: Sequence[ModuleWindowSarRecord], main: _Analysis
) -> list[list[Cell]]:
    rows: list[list[Cell]] = []
    for model, units in _secondary_models(context, records, main):
        fit = _fit_mixed(context, _prepared(context, units))
        rows += mixed_rows(model, fit, CLASS_EXPLORATORY, only_term=_TERM)
    return rows


def _secondary_models(
    context: AnalysisContext, records: Sequence[ModuleWindowSarRecord], main: _Analysis
) -> list[tuple[str, list[GrowthUnit]]]:
    minimum = context.settings.min_prs_per_unit
    models = [("janelas_60_dias", sixty_day_units(records, minimum))]
    models += [(f"minimo_{count}_prs", eligible_units(records, count)) for count in _ALT_MINIMUMS]
    models += [
        ("defasagem_1_janela", lagged_units(records, minimum)),
        ("sem_tres_maiores_crescimentos", without_largest_growths(main.units, _LARGEST_DROPPED)),
    ]
    return models


def _robustness_rows(context: AnalysisContext, main: _Analysis) -> list[list[Cell]]:
    """OLS com erro padrão agrupado ao lado do clássico e o modelo misto sem cada linguagem."""
    rows: list[list[Cell]] = []
    if main.units:
        ols = _fit_ols(context, main.units)
        rows += ols_rows("ols_agrupado_repositorio", ols, CLASS_EXPLORATORY)
    for language in sorted({unit.language for unit in main.units}, key=lambda item: item.value):
        subset = [unit for unit in main.units if unit.language is not language]
        fit = _fit_mixed(context, _prepared(context, subset))
        rows += mixed_rows(f"sem_{language.value}", fit, CLASS_EXPLORATORY, only_term=_TERM)
    return rows


def _scatter(analysis: _Analysis) -> ScatterSpec:
    return ScatterSpec(
        title="SAR encolhido x crescimento relativo da fronteira",
        x_label="SAR encolhido",
        y_label="Crescimento relativo (limitado aos percentis)",
        x=tuple(analysis.sar),
        y=analysis.growth,
        fit_line=True,
    )
