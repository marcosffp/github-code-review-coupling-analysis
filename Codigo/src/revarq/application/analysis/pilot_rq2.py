"""RQ2 do piloto (exploratória): ASI por release e tendência de cada repositório."""

import statistics
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.analysis_input import AnalysisInput
from revarq.domain.models.language import Language
from revarq.domain.models.release_metrics_record import ReleaseMetricsRecord
from revarq.domain.models.repo_id import RepoId
from revarq.ports.analysis_sink import AnalysisSink, Cell
from revarq.ports.chart_renderer import ChartRenderer, LineSeries, LinesSpec
from revarq.ports.statistical_tests import StatisticalTests, Trend, TrendDirection

__all__ = ["analyze_pilot_rq2"]

_RELEASE_COUNT = 6
_DIRECTION_LABELS: dict[TrendDirection, str] = {
    "increasing": "crescente",
    "decreasing": "decrescente",
    "none": "sem_tendencia",
}

_RELEASE_HEADER = ("repo_id", "linguagem", "release", "asi", "delta_i_release")
_TREND_HEADER = ("repo_id", "linguagem", "n", "tau", "p", "tendencia")
_SUMMARY_HEADER = (
    "linguagem",
    "repos",
    "crescente",
    "decrescente",
    "sem_tendencia",
    "tau_mediano",
    "n_ignorados",
)


@dataclass(frozen=True, slots=True)
class _RepoTrend:
    repo_id: RepoId
    language: Language
    asis: tuple[float | None, ...]
    trend: Trend


def analyze_pilot_rq2(
    data: AnalysisInput,
    stats: StatisticalTests,
    charts: ChartRenderer,
    sink: AnalysisSink,
) -> None:
    """Grava ``rq2_asi_por_release``, ``rq2_tendencia_por_repo``, ``rq2_resumo_linguagem``
    e o gráfico ``rq2_asi_linhas``."""
    records = data.release_metrics_of(None)
    sink.table("rq2_asi_por_release", _RELEASE_HEADER, [_release_row(data, r) for r in records])
    trends = _trends(data, stats, records)
    sink.table("rq2_tendencia_por_repo", _TREND_HEADER, [_trend_row(item) for item in trends])
    sink.table(
        "rq2_resumo_linguagem",
        _SUMMARY_HEADER,
        [_summary_row(language, trends) for language in data.languages()],
    )
    charts.render(_lines_spec(trends), sink.chart_path("rq2_asi_linhas"))


def _release_row(data: AnalysisInput, record: ReleaseMetricsRecord) -> list[Cell]:
    return [
        record.repo_id.value,
        data.language_for(record.repo_id).value,
        record.release_index.label,
        record.asi,
        record.delta_i_release,
    ]


def _asi_series(records: Sequence[ReleaseMetricsRecord]) -> dict[RepoId, list[float | None]]:
    """ASI de R0 a R5 por repositório (``None`` onde a release ou o ASI faltam)."""
    series: dict[RepoId, list[float | None]] = defaultdict(lambda: [None] * _RELEASE_COUNT)
    for record in records:
        position = record.release_index.position
        if position >= _RELEASE_COUNT:
            raise ContractViolation(
                f"{record.repo_id}: release {record.release_index} is beyond R{_RELEASE_COUNT - 1}"
            )
        series[record.repo_id][position] = record.asi
    return series


def _trends(
    data: AnalysisInput, stats: StatisticalTests, records: Sequence[ReleaseMetricsRecord]
) -> list[_RepoTrend]:
    series = _asi_series(records)
    return [
        _RepoTrend(repo, data.language_for(repo), tuple(asis), stats.trend(asis))
        for repo, asis in sorted(series.items(), key=lambda item: item[0].value)
    ]


def _trend_row(item: _RepoTrend) -> list[Cell]:
    trend = item.trend
    return [
        item.repo_id.value,
        item.language.value,
        trend.n,
        trend.tau,
        trend.p_value,
        _DIRECTION_LABELS[trend.direction],
    ]


def _summary_row(language: Language, trends: Sequence[_RepoTrend]) -> list[Cell]:
    own = [item.trend for item in trends if item.language is language]
    taus = [trend.tau for trend in own if trend.tau is not None]
    counts = [sum(trend.direction == name for trend in own) for name in _DIRECTION_LABELS]
    median = statistics.median(taus) if taus else None
    return [language.value, len(own), *counts, median, len(own) - len(taus)]


def _lines_spec(trends: Sequence[_RepoTrend]) -> LinesSpec:
    positions = tuple(float(position) for position in range(_RELEASE_COUNT))
    return LinesSpec(
        title="ASI por release",
        x_label="Release (R0 a R5)",
        y_label="ASI",
        series=tuple(LineSeries(item.repo_id.value, positions, item.asis) for item in trends),
    )
