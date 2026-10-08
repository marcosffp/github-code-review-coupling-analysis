"""RQ1: distribuição da atividade de revisão e concentração no topo (protocolo, seção 9)."""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from revarq.application.analysis.study_scopes import (
    CLASS_EXPLORATORY,
    MAIN_POPULATION,
    Population,
    StudyScope,
    language_scopes,
    populations_of,
    repository_scopes,
)
from revarq.domain.models.pull_request_sar_record import PullRequestSarRecord
from revarq.domain.models.study_analysis_input import StudyAnalysisInput
from revarq.ports.analysis_sink import AnalysisSink, Cell
from revarq.ports.chart_renderer import ChartRenderer, HistogramSpec
from revarq.ports.statistical_tests import Descriptives, StatisticalTests

__all__ = ["analyze_rq1"]

_TOP_SHARE_DENOMINATOR = 5  # 20% dos PRs, em aritmética inteira (sem erro de ponto flutuante)

_DESCRIPTIVES_HEADER = (
    "populacao",
    "nivel",
    "escopo",
    "metrica",
    "n",
    "media",
    "desvio",
    "minimo",
    "q1",
    "mediana",
    "q3",
    "maximo",
    "assimetria",
    "classe",
)
_CONCENTRATION_HEADER = (
    "populacao",
    "nivel",
    "escopo",
    "n_prs",
    "prs_top20",
    "fracao_sar_top20",
    "classe",
)


@dataclass(frozen=True, slots=True)
class _Metric:
    slug: str
    label: str
    value_of: Callable[[PullRequestSarRecord], float]


_METRICS = (
    _Metric("dr", "DR (densidade de revisão)", lambda r: r.review_density),
    _Metric("ti", "TI (taxa de iteração)", lambda r: r.iteration_rate),
    _Metric("ar", "AR (abrangência relativa)", lambda r: r.relative_coverage),
    _Metric("nr", "NR (número de revisores)", lambda r: float(r.reviewer_count)),
    _Metric("sar", "SAR principal (ranks percentis)", lambda r: r.review_activity_score),
    _Metric("sar_minmax", "SAR min-max (sensibilidade)", lambda r: r.sar_minmax),
    _Metric("sar_winsor", "SAR winsorizado (sensibilidade)", lambda r: r.sar_winsor),
    _Metric("n_aprovacoes", "Aprovações", lambda r: float(r.approval_count)),
    _Metric("n_changes_requested", "Changes requested", lambda r: float(r.changes_requested_count)),
    _Metric(
        "n_comentarios_conversa",
        "Comentários de conversa",
        lambda r: float(r.conversation_comment_count),
    ),
)
_HISTOGRAM_SLUGS = ("dr", "ti", "ar", "nr", "sar")


def analyze_rq1(
    data: StudyAnalysisInput,
    stats: StatisticalTests,
    charts: ChartRenderer,
    sink: AnalysisSink,
) -> None:
    """Grava ``rq1_descritivas``, ``rq1_concentracao`` e um histograma por componente.

    Tudo é exploratório (o protocolo fixa só RQ3 e RQ4 como testes principais). As descritivas
    e a concentração são calculadas na população principal e em cada conjunto de sensibilidade,
    no geral e por linguagem; por repositório, só na população principal. A concentração é a
    fração da soma do SAR principal que os 20% de PRs com maior SAR (``ceil(n/5)``, empates
    por repositório e número) reúnem.
    """
    populations = populations_of(data.require_pull_requests())
    scoped = [(population, scope) for population in populations for scope in _scopes(population)]
    sink.table(
        "rq1_descritivas",
        _DESCRIPTIVES_HEADER,
        [
            row
            for population, scope in scoped
            for row in _descriptive_rows(population, scope, stats)
        ],
    )
    sink.table(
        "rq1_concentracao",
        _CONCENTRATION_HEADER,
        [_concentration_row(population, scope) for population, scope in scoped],
    )
    _render_histograms(populations[0], charts, sink)


def _scopes(population: Population) -> tuple[StudyScope, ...]:
    scopes = language_scopes(population.rows)
    if population.label == MAIN_POPULATION:
        return (*scopes, *repository_scopes(population.rows))
    return scopes


def _descriptive_rows(
    population: Population, scope: StudyScope, stats: StatisticalTests
) -> list[list[Cell]]:
    return [
        _descriptive_row(population, scope, metric, stats.descriptives(_values(metric, scope.rows)))
        for metric in _METRICS
    ]


def _values(metric: _Metric, rows: Sequence[PullRequestSarRecord]) -> list[float]:
    return [metric.value_of(row) for row in rows]


def _descriptive_row(
    population: Population, scope: StudyScope, metric: _Metric, d: Descriptives
) -> list[Cell]:
    return [
        population.label,
        scope.level,
        scope.label,
        metric.slug,
        d.n,
        d.mean,
        d.std,
        d.minimum,
        d.q1,
        d.median,
        d.q3,
        d.maximum,
        d.skewness,
        CLASS_EXPLORATORY,
    ]


def _concentration_row(population: Population, scope: StudyScope) -> list[Cell]:
    ranked = sorted(
        scope.rows,
        key=lambda row: (-row.review_activity_score, row.repo_id.value, row.pr_id),
    )
    top_count = -(-len(ranked) // _TOP_SHARE_DENOMINATOR)
    sars = [row.review_activity_score for row in ranked]
    return [
        population.label,
        scope.level,
        scope.label,
        len(ranked),
        top_count,
        _top_fraction(sars, top_count),
        CLASS_EXPLORATORY,
    ]


def _top_fraction(sorted_desc: Sequence[float], top_count: int) -> float | None:
    total = math.fsum(sorted_desc)
    if total == 0:
        return None
    return math.fsum(sorted_desc[:top_count]) / total


def _render_histograms(main: Population, charts: ChartRenderer, sink: AnalysisSink) -> None:
    for metric in _METRICS:
        if metric.slug not in _HISTOGRAM_SLUGS:
            continue
        spec = HistogramSpec(
            title=f"Distribuição de {metric.label}",
            x_label=metric.label,
            values=tuple(_values(metric, main.rows)),
        )
        charts.render(spec, sink.chart_path(f"rq1_hist_{metric.slug}"))
