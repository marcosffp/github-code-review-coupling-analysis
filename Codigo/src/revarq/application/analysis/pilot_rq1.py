"""RQ1 do piloto (exploratória): distribuição da atividade de revisão (SAR do piloto)."""

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from revarq.application.analysis.scopes import Scope, scopes_of
from revarq.domain.errors import ContractViolation
from revarq.domain.models.analysis_input import AnalysisInput
from revarq.domain.models.pull_request_metrics_record import PullRequestMetricsRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.ports.analysis_sink import AnalysisSink, Cell
from revarq.ports.chart_renderer import ChartRenderer, HistogramSpec
from revarq.ports.statistical_tests import Descriptives, StatisticalTests

__all__ = ["analyze_pilot_rq1"]

type _PrKey = tuple[str, int]

_TOP_SHARE_DENOMINATOR = 5  # 20% dos PRs, em aritmética inteira (sem erro de ponto flutuante)

_DESCRIPTIVES_HEADER = (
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
)
_CONCENTRATION_HEADER = ("escopo", "n_prs", "prs_top20", "fracao_sar_top20")


@dataclass(frozen=True, slots=True)
class _Metric:
    slug: str
    label: str
    value_of: Callable[[PullRequestMetricsRecord, Mapping[_PrKey, int]], float]


_METRICS = (
    _Metric("dr", "DR (densidade de revisão)", lambda record, _: record.review_density),
    _Metric("ti", "TI (taxa de iteração)", lambda record, _: record.iteration_rate),
    _Metric("ar", "AR (abrangência relativa)", lambda record, _: record.relative_coverage),
    _Metric("sar", "SAR (score de atividade de revisão)", lambda r, _: r.review_activity_score),
    _Metric("n_revisores", "Número de revisores", lambda r, reviewers: reviewers[_key(r)]),
)


def analyze_pilot_rq1(
    data: AnalysisInput,
    stats: StatisticalTests,
    charts: ChartRenderer,
    sink: AnalysisSink,
) -> None:
    """Grava ``rq1_descritivas``, ``rq1_concentracao`` e um histograma por métrica (geral)."""
    reviewers = _reviewer_counts(data)
    scopes = scopes_of(data)
    sink.table(
        "rq1_descritivas",
        _DESCRIPTIVES_HEADER,
        [row for scope in scopes for row in _descriptive_rows(data, reviewers, stats, scope)],
    )
    sink.table(
        "rq1_concentracao",
        _CONCENTRATION_HEADER,
        [_concentration_row(data, scope) for scope in scopes],
    )
    _render_histograms(data, reviewers, charts, sink)


def _key(record: PullRequestMetricsRecord | PullRequestRecord) -> _PrKey:
    return (record.repo_id.value, record.pr_id)


def _reviewer_counts(data: AnalysisInput) -> dict[_PrKey, int]:
    """Pareia cada PR com sua métrica; PR sem métrica (ou o inverso) viola o contrato.

    PR sem arquivo de produção não tem DR nem AR e, por isso, não tem métrica: fica fora.
    """
    counts = {_key(pr): pr.reviewer_count for pr in data.pull_requests if pr.production_files >= 1}
    metric_keys = {_key(record) for record in data.pr_metrics}
    unpaired = sorted(metric_keys.symmetric_difference(counts))
    if unpaired:
        raise ContractViolation(
            f"PRs and PR metrics do not match: {unpaired[:3]}; run revarq-validate"
        )
    return counts


def _values(
    metric: _Metric, records: Sequence[PullRequestMetricsRecord], reviewers: Mapping[_PrKey, int]
) -> list[float]:
    return [float(metric.value_of(record, reviewers)) for record in records]


def _descriptive_rows(
    data: AnalysisInput,
    reviewers: Mapping[_PrKey, int],
    stats: StatisticalTests,
    scope: Scope,
) -> list[list[Cell]]:
    records = data.pr_metrics_of(scope.language)
    return [
        _descriptive_row(scope, metric, stats.descriptives(_values(metric, records, reviewers)))
        for metric in _METRICS
    ]


def _descriptive_row(scope: Scope, metric: _Metric, d: Descriptives) -> list[Cell]:
    return [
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
    ]


def _concentration_row(data: AnalysisInput, scope: Scope) -> list[Cell]:
    sars = sorted(
        (record.review_activity_score for record in data.pr_metrics_of(scope.language)),
        reverse=True,
    )
    top_count = -(-len(sars) // _TOP_SHARE_DENOMINATOR)
    return [scope.label, len(sars), top_count, _top_fraction(sars, top_count)]


def _top_fraction(sorted_desc: Sequence[float], top_count: int) -> float | None:
    total = math.fsum(sorted_desc)
    if total == 0:
        return None
    return math.fsum(sorted_desc[:top_count]) / total


def _render_histograms(
    data: AnalysisInput,
    reviewers: Mapping[_PrKey, int],
    charts: ChartRenderer,
    sink: AnalysisSink,
) -> None:
    records = data.pr_metrics_of(None)
    for metric in _METRICS:
        spec = HistogramSpec(
            title=f"Distribuição de {metric.label}",
            x_label=metric.label,
            values=tuple(_values(metric, records, reviewers)),
        )
        charts.render(spec, sink.chart_path(f"rq1_hist_{metric.slug}"))
