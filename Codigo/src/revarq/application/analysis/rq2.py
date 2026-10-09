"""RQ2: evolução das arestas entre módulos por snapshot (protocolo, seção 9)."""

import statistics
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from revarq.application.analysis.study_scopes import CLASS_EXPLORATORY
from revarq.domain.inference.mixed_fit import MixedFit, TrendComparison
from revarq.domain.models.language import Language
from revarq.domain.models.module_window_sar_record import ModuleWindowSarRecord
from revarq.domain.models.study_analysis_input import StudyAnalysisInput
from revarq.ports.analysis_sink import AnalysisSink, Cell
from revarq.ports.chart_renderer import ChartRenderer, LineSeries, LinesSpec
from revarq.ports.statistical_tests import Trend, TrendDirection
from revarq.ports.study_statistics import StudyStatistics

__all__ = ["analyze_rq2"]

_DIRECTION_LABELS: dict[TrendDirection, str] = {
    "increasing": "crescente",
    "decreasing": "decrescente",
    "none": "sem_tendencia",
}

_COUNT_HEADER = ("repo_id", "linguagem", "janela", "arestas_entre", "n_modulos", "classe")
_MODEL_HEADER = (
    "linguagem",
    "modelo",
    "status",
    "n",
    "n_repos",
    "variancia_repo",
    "log_verossimilhanca",
    "aic",
    "bic",
    "coef_t",
    "ep_t",
    "p_t",
    "coef_t2",
    "ep_t2",
    "p_t2",
    "mensagem",
    "classe",
)
_COMPARISON_HEADER = (
    "linguagem",
    "estatistica_lrt",
    "p_lrt",
    "preferido_lrt",
    "preferido_aic",
    "preferido_bic",
    "classe",
)
_TREND_HEADER = ("repo_id", "linguagem", "n", "tau", "p", "tendencia", "classe")
_SUMMARY_HEADER = (
    "linguagem",
    "repos",
    "crescente",
    "decrescente",
    "sem_tendencia",
    "tau_mediano",
    "n_ignorados",
    "classe",
)


@dataclass(frozen=True, slots=True)
class _Snapshot:
    """As arestas entre módulos de um repositório no snapshot de uma janela."""

    repo_id: str
    language: Language
    window: int
    between_edges: float
    modules: int


def analyze_rq2(
    data: StudyAnalysisInput,
    stats: StudyStatistics,
    charts: ChartRenderer,
    sink: AnalysisSink,
) -> None:
    """Grava ``rq2_arestas_por_janela``, ``rq2_modelos``, ``rq2_comparacao``,
    ``rq2_tendencia_por_repo``, ``rq2_resumo_linguagem`` e o gráfico ``rq2_arestas_linhas``.

    O número de arestas entre módulos de um repositório num snapshot é metade da soma de ``b``
    (cada aresta conta 1 para o módulo de origem e 1 para o de destino) sobre os módulos da
    janela, de ``metricas_modulo_janela``. Os níveis de arestas não são comparáveis entre as
    linguagens, então modelo e resumo são por linguagem. O tempo é o número da janela. Tudo
    é exploratório; PELT não entra (protocolo, seção 9).
    """
    snapshots = _snapshots(data.require_module_windows())
    sink.table("rq2_arestas_por_janela", _COUNT_HEADER, [_count_row(s) for s in snapshots])
    comparisons = {
        language: _compare(stats, [s for s in snapshots if s.language is language])
        for language in data.languages()
    }
    sink.table("rq2_modelos", _MODEL_HEADER, _model_rows(comparisons))
    sink.table("rq2_comparacao", _COMPARISON_HEADER, _comparison_rows(comparisons))
    trends = _trends(stats, snapshots)
    sink.table("rq2_tendencia_por_repo", _TREND_HEADER, [_trend_row(*item) for item in trends])
    sink.table(
        "rq2_resumo_linguagem",
        _SUMMARY_HEADER,
        [_summary_row(language, trends) for language in data.languages()],
    )
    charts.render(_lines_spec(snapshots), sink.chart_path("rq2_arestas_linhas"))


def _snapshots(units: Sequence[ModuleWindowSarRecord]) -> list[_Snapshot]:
    boundary: dict[tuple[str, int], int] = defaultdict(int)
    modules: dict[tuple[str, int], int] = defaultdict(int)
    language: dict[str, Language] = {}
    for unit in units:
        key = (unit.repo_id.value, unit.window)
        boundary[key] += unit.boundary
        modules[key] += 1
        language[unit.repo_id.value] = unit.language
    return [
        _Snapshot(
            repo, language[repo], window, boundary[(repo, window)] / 2, modules[(repo, window)]
        )
        for repo, window in sorted(boundary)
    ]


def _count_row(snapshot: _Snapshot) -> list[Cell]:
    return [
        snapshot.repo_id,
        snapshot.language.value,
        snapshot.window,
        snapshot.between_edges,
        snapshot.modules,
        CLASS_EXPLORATORY,
    ]


def _compare(stats: StudyStatistics, snapshots: Sequence[_Snapshot]) -> TrendComparison:
    return stats.compare_trend_models(
        [s.between_edges for s in snapshots],
        [float(s.window) for s in snapshots],
        [s.repo_id for s in snapshots],
    )


def _model_rows(comparisons: Mapping[Language, TrendComparison]) -> list[list[Cell]]:
    return [
        _model_row(language, name, fit)
        for language, comparison in comparisons.items()
        for name, fit in (("linear", comparison.linear), ("quadratico", comparison.quadratic))
    ]


def _model_row(language: Language, name: str, fit: MixedFit) -> list[Cell]:
    linear, square = fit.term("t"), fit.term("t_squared")
    return [
        language.value,
        name,
        fit.status,
        fit.n,
        fit.n_groups,
        fit.group_variance,
        fit.log_likelihood,
        fit.aic,
        fit.bic,
        linear.coefficient if linear else None,
        linear.std_error if linear else None,
        linear.p_value if linear else None,
        square.coefficient if square else None,
        square.std_error if square else None,
        square.p_value if square else None,
        fit.message or None,
        CLASS_EXPLORATORY,
    ]


def _comparison_rows(comparisons: Mapping[Language, TrendComparison]) -> list[list[Cell]]:
    return [
        [
            language.value,
            item.lrt_statistic,
            item.lrt_p_value,
            item.preferred_by_lrt,
            item.preferred_by_aic,
            item.preferred_by_bic,
            CLASS_EXPLORATORY,
        ]
        for language, item in comparisons.items()
    ]


def _trends(
    stats: StudyStatistics, snapshots: Sequence[_Snapshot]
) -> list[tuple[str, Language, Trend]]:
    result = stats.trend_by_group(
        [s.between_edges for s in snapshots],
        [float(s.window) for s in snapshots],
        [s.repo_id for s in snapshots],
    )
    language = {s.repo_id: s.language for s in snapshots}
    return [(repo, language[repo], result[repo]) for repo in sorted(result)]


def _trend_row(repo: str, language: Language, trend: Trend) -> list[Cell]:
    return [
        repo,
        language.value,
        trend.n,
        trend.tau,
        trend.p_value,
        _DIRECTION_LABELS[trend.direction],
        CLASS_EXPLORATORY,
    ]


def _summary_row(language: Language, trends: Sequence[tuple[str, Language, Trend]]) -> list[Cell]:
    own = [trend for _, item_language, trend in trends if item_language is language]
    taus = [trend.tau for trend in own if trend.tau is not None]
    counts = [sum(trend.direction == name for trend in own) for name in _DIRECTION_LABELS]
    median = statistics.median(taus) if taus else None
    return [language.value, len(own), *counts, median, len(own) - len(taus), CLASS_EXPLORATORY]


def _lines_spec(snapshots: Sequence[_Snapshot]) -> LinesSpec:
    by_repo: dict[str, list[_Snapshot]] = defaultdict(list)
    for snapshot in snapshots:
        by_repo[snapshot.repo_id].append(snapshot)
    return LinesSpec(
        title="Arestas entre módulos por janela",
        x_label="Janela",
        y_label="Arestas entre módulos",
        series=tuple(
            LineSeries(
                repo,
                tuple(float(s.window) for s in items),
                tuple(s.between_edges for s in items),
            )
            for repo, items in sorted(by_repo.items())
        ),
    )
