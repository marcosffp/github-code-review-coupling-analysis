"""RQ3: SAR residual contra o churn de arestas do PR (protocolo, seção 9)."""

import math
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final

from revarq.application.analysis.context import AnalysisContext
from revarq.application.analysis.power_report import (
    Effect,
    PowerCase,
    RqReport,
    power_row,
    reliability_report,
    standardized_effect,
)
from revarq.application.analysis.regression_rows import REGRESSION_HEADER, regression_rows
from revarq.application.analysis.study_scopes import CLASS_EXPLORATORY, CLASS_PRINCIPAL
from revarq.application.analysis.units import population_pairs, units_of
from revarq.domain.inference.regression_fit import RegressionFit, RegressionKind
from revarq.domain.inference.resampling import BootstrapSummary
from revarq.domain.metrics.sensitivity_sets import SENSITIVITY_FILTERS, SensitivitySet
from revarq.domain.models.language import Language
from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.models.pull_request_sar_record import PullRequestSarRecord
from revarq.domain.models.size_band import SizeBand, size_band
from revarq.domain.models.study_analysis_input import StudyAnalysisInput
from revarq.ports.analysis_sink import AnalysisSink, Cell
from revarq.ports.chart_renderer import ChartRenderer, ScatterSpec

__all__ = ["analyze_rq3"]

_EXTRA_HEADER = (
    "efeito_padronizado",
    "efeito_ic_baixo",
    "efeito_ic_alto",
    "bootstrap_dp",
    "bootstrap_ic_baixo",
    "bootstrap_ic_alto",
    "bootstrap_validas",
    "bootstrap_status",
)
_RQ: Final = "rq3"
_TEST: Final = "ols_log1p_churn_total~sar_residual"
_ROBUSTNESS_SETS: Final = (
    SensitivitySet.NO_MODULE_CHANGES,
    SensitivitySet.NO_LARGE_PRS,
    SensitivitySet.ONLY_REVIEWED,
    SensitivitySet.NO_BOTS,
    SensitivitySet.NO_AI_AGENTS,
)


@dataclass(frozen=True, slots=True)
class _Obs:
    """Um PR da população principal com a sua resposta de acoplamento ``ok``."""

    pr: PullRequestSarRecord
    edge: PullRequestEdgeRecord


type _Value = Callable[[_Obs], float]


@dataclass(frozen=True, slots=True)
class _Variable:
    name: str
    value: _Value


def _residual(obs: _Obs) -> float:
    return obs.pr.sar_residual if obs.pr.sar_residual is not None else math.nan


_RESIDUAL = _Variable("sar_residual", _residual)
_RANK = _Variable("sar", lambda o: o.pr.review_activity_score)
_MINMAX = _Variable("sar_minmax", lambda o: o.pr.sar_minmax)
_WINSOR = _Variable("sar_winsor", lambda o: o.pr.sar_winsor)

_CHURN_TOTAL = _Variable("log1p_churn_total", lambda o: math.log1p(o.edge.churn_total or 0))
_CHURN_BETWEEN = _Variable("log1p_churn_entre", lambda o: math.log1p(o.edge.churn_between or 0))
_CHURN_WITHIN = _Variable("log1p_churn_intra", lambda o: math.log1p(o.edge.churn_within or 0))
_BOUNDARY_DELTA = _Variable("delta_fronteira", lambda o: float(o.edge.boundary_delta or 0))
_ANY_CHURN = _Variable("churn_total_maior_que_zero", lambda o: float((o.edge.churn_total or 0) > 0))


@dataclass(frozen=True, slots=True)
class _Spec:
    """Um modelo: resposta, explicativa, tipo (OLS ou logística) e se leva a interação."""

    response: _Variable
    exposure: _Variable
    kind: RegressionKind = "ols"
    interaction: bool = False


_MAIN = _Spec(_CHURN_TOTAL, _RESIDUAL)


def analyze_rq3(
    data: StudyAnalysisInput,
    context: AnalysisContext,
    charts: ChartRenderer,
    sink: AnalysisSink,
) -> RqReport:
    """Grava ``rq3_principal``, ``rq3_secundarias``, ``rq3_robustez`` e o gráfico
    ``rq3_sar_residual_churn``; devolve as linhas de poder e de confiabilidade.

    População: PRs da população principal com ``pr_arestas`` ``ok`` e SAR residual calculado.
    O teste principal é o OLS de ``log1p(churn_total)`` sobre o SAR residual, com
    ``log1p(linhas)``, ``log1p(arquivos)``, módulos tocados e tipo de PR, erro padrão agrupado
    por repositório (o clássico vem ao lado) e bootstrap de repositórios. Secundárias e
    robustez são exploratórias. Um modelo que falha estatisticamente vira uma linha com o
    ``status``, sem interromper os outros.
    """
    observations = _observations(data)
    main_rows, report = _main(context, observations, data)
    sink.table("rq3_principal", (*REGRESSION_HEADER, *_EXTRA_HEADER), main_rows)
    sink.table("rq3_secundarias", REGRESSION_HEADER, _secondary_rows(context, observations))
    sink.table("rq3_robustez", REGRESSION_HEADER, _robustness_rows(context, observations))
    charts.render(_scatter(observations), sink.chart_path("rq3_sar_residual_churn"))
    return report


def _observations(data: StudyAnalysisInput) -> list[_Obs]:
    edges = data.ok_edges()
    found = [
        _Obs(row, edges[(row.repo_id.value, row.pr_id)])
        for row in data.require_pull_requests()
        if (row.repo_id.value, row.pr_id) in edges and row.sar_residual is not None
    ]
    return sorted(found, key=lambda o: (o.pr.repo_id.value, o.pr.pr_id))


def _predictors(obs: Sequence[_Obs], spec: _Spec) -> dict[str, list[float | str]]:
    columns: dict[str, list[float | str]] = {
        spec.exposure.name: [spec.exposure.value(o) for o in obs],
        "log_linhas": [math.log1p(o.pr.changed_lines) for o in obs],
        "log_arquivos": [math.log1p(o.pr.changed_files) for o in obs],
        "n_modulos": [float(o.pr.touched_module_count) for o in obs],
        "tipo_pr": [o.pr.pr_type.value for o in obs],
    }
    if spec.interaction:
        columns.update(_interaction_columns(obs, spec.exposure))
    return columns


def _languages(obs: Sequence[_Obs]) -> list[Language]:
    return sorted({o.pr.language for o in obs}, key=lambda language: language.value)


def _interaction_columns(obs: Sequence[_Obs], exposure: _Variable) -> dict[str, list[float | str]]:
    """``linguagem`` (dummies) e a explicativa vezes cada linguagem, menos a de referência."""
    columns: dict[str, list[float | str]] = {"linguagem": [o.pr.language.value for o in obs]}
    for language in _languages(obs)[1:]:
        columns[f"{exposure.name}_x_{language.value}"] = [
            exposure.value(o) if o.pr.language is language else 0.0 for o in obs
        ]
    return columns


def _insufficient(spec: _Spec, obs: Sequence[_Obs], message: str) -> RegressionFit:
    clusters = len({o.pr.repo_id.value for o in obs})
    return RegressionFit(spec.kind, "insufficient_data", (), None, len(obs), clusters, (), message)


def _fit(context: AnalysisContext, obs: Sequence[_Obs], spec: _Spec) -> RegressionFit:
    if not obs:
        return _insufficient(spec, obs, "no pull request in the subset")
    y = [spec.response.value(o) for o in obs]
    clusters = [o.pr.repo_id.value for o in obs]
    fit = context.stats.fit_logit if spec.kind == "logit" else context.stats.fit_ols
    return fit(y, _predictors(obs, spec), clusters)


def _main(
    context: AnalysisContext, obs: Sequence[_Obs], data: StudyAnalysisInput
) -> tuple[list[list[Cell]], RqReport]:
    fit = _fit(context, obs, _MAIN)
    rows = [[*row, *_no_extra()] for row in regression_rows("principal", fit, CLASS_PRINCIPAL)]
    effect = None
    term = fit.term(_RESIDUAL.name)
    if fit.ok and term is not None:
        effect = standardized_effect(
            term.coefficient,
            (term.ci_low, term.ci_high),
            [_RESIDUAL.value(o) for o in obs],
            [_CHURN_TOTAL.value(o) for o in obs],
        )
        boot = _bootstrap(context, obs)
        rows = [_with_extras(row, effect, boot) for row in rows]
    return rows, _report(context, obs, data, fit, effect)


def _no_extra() -> list[Cell]:
    return [None] * len(_EXTRA_HEADER)


def _with_extras(row: list[Cell], effect: Effect | None, boot: BootstrapSummary) -> list[Cell]:
    """Preenche as colunas extras na linha da explicativa; as outras ficam vazias."""
    if row[1] != _RESIDUAL.name:
        return row
    standardized: list[Cell] = (
        [None, None, None] if effect is None else [effect.rho, effect.ci_low, effect.ci_high]
    )
    boot_cells: list[Cell] = [boot.std, boot.ci_low, boot.ci_high, boot.n_valid, boot.status]
    return [*row[: -len(_EXTRA_HEADER)], *standardized, *boot_cells]


def _bootstrap(context: AnalysisContext, obs: Sequence[_Obs]) -> BootstrapSummary:
    by_repo: dict[str, list[_Obs]] = defaultdict(list)
    for o in obs:
        by_repo[o.pr.repo_id.value].append(o)

    def statistic(rows: Sequence[_Obs]) -> float | None:
        term = _fit(context, rows, _MAIN).term(_RESIDUAL.name)
        return term.coefficient if term is not None else None

    return context.stats.bootstrap_clusters(
        by_repo, statistic, n=context.settings.bootstrap_replicates, seed=context.seed
    )


def _report(
    context: AnalysisContext,
    obs: Sequence[_Obs],
    data: StudyAnalysisInput,
    fit: RegressionFit,
    effect: Effect | None,
) -> RqReport:
    units = units_of(population_pairs(data))
    reliability, reliability_rows = reliability_report(context, units)
    sizes: dict[str, int] = defaultdict(int)
    for o in obs:
        sizes[o.pr.repo_id.value] += 1
    case = PowerCase(_RQ, _TEST, fit.status, tuple(sizes.values()), effect, reliability)
    return RqReport((power_row(context, case),), tuple(reliability_rows))


def _secondary_rows(context: AnalysisContext, obs: Sequence[_Obs]) -> list[list[Cell]]:
    rows: list[list[Cell]] = []
    for model, subset, spec in _secondary_models(obs):
        fit = _fit(context, subset, spec)
        rows += regression_rows(model, fit, CLASS_EXPLORATORY)
    return rows


def _secondary_models(obs: Sequence[_Obs]) -> list[tuple[str, Sequence[_Obs], _Spec]]:
    models: list[tuple[str, Sequence[_Obs], _Spec]] = [
        ("duas_partes_logistica", obs, _Spec(_ANY_CHURN, _RESIDUAL, "logit")),
        (
            "duas_partes_magnitude",
            [o for o in obs if (o.edge.churn_total or 0) > 0],
            _MAIN,
        ),
    ]
    for band in SizeBand:
        stratum = [o for o in obs if size_band(o.pr.changed_lines) is band]
        models.append((f"estrato_tamanho_{band.value}", stratum, _MAIN))
    models.append(("interacao_sar_linguagem", obs, _interaction_model(obs)))
    for response in (_CHURN_BETWEEN, _CHURN_WITHIN, _BOUNDARY_DELTA):
        models.append((f"resposta_{response.name}", obs, _Spec(response, _RESIDUAL)))
    return models


def _interaction_model(obs: Sequence[_Obs]) -> _Spec:
    return _Spec(_CHURN_TOTAL, _RESIDUAL, interaction=len(_languages(obs)) >= 2)  # noqa: PLR2004


def _robustness_rows(context: AnalysisContext, obs: Sequence[_Obs]) -> list[list[Cell]]:
    rows: list[list[Cell]] = []
    for model, subset, spec in _robustness_models(obs):
        fit = _fit(context, subset, spec)
        rows += regression_rows(model, fit, CLASS_EXPLORATORY, only_term=spec.exposure.name)
    return rows


def _robustness_models(obs: Sequence[_Obs]) -> list[tuple[str, Sequence[_Obs], _Spec]]:
    models: list[tuple[str, Sequence[_Obs], _Spec]] = []
    for language in _languages(obs):
        subset = [o for o in obs if o.pr.language is not language]
        models.append((f"sem_{language.value}", subset, _MAIN))
    for sensitivity in _ROBUSTNESS_SETS:
        keep = SENSITIVITY_FILTERS[sensitivity]
        models.append((sensitivity.value, [o for o in obs if keep(o.pr)], _MAIN))
    for index in (_RANK, _MINMAX, _WINSOR):
        models.append((f"indice_{index.name}", obs, _Spec(_CHURN_TOTAL, index)))
    return models


def _scatter(obs: Sequence[_Obs]) -> ScatterSpec:
    return ScatterSpec(
        title="SAR residual x churn de arestas (log1p)",
        x_label="SAR residual",
        y_label="log1p(churn_total)",
        x=tuple(_RESIDUAL.value(o) for o in obs),
        y=tuple(_CHURN_TOTAL.value(o) for o in obs),
        fit_line=True,
    )
