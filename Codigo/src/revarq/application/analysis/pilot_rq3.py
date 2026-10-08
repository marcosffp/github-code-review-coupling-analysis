"""RQ3 do piloto (exploratória): SAR contra a variação de instabilidade (ΔI) dos PRs."""

from collections.abc import Sequence

from revarq.domain.models.analysis_input import AnalysisInput
from revarq.domain.models.pull_request_metrics_record import PullRequestMetricsRecord
from revarq.ports.analysis_sink import AnalysisSink, Cell
from revarq.ports.chart_renderer import ChartRenderer, ScatterSpec
from revarq.ports.run_logger import RunLogger
from revarq.ports.statistical_tests import Regression, StatisticalTests, UnestimableRegression

__all__ = ["analyze_pilot_rq3"]

type _Observation = tuple[PullRequestMetricsRecord, float]

_MIN_TYPES_FOR_DUMMIES = 2
_CORRELATION_HEADER = ("par", "rho", "p", "n", "n_ignorados")
_REGRESSION_HEADER = (
    "termo",
    "coeficiente",
    "erro_padrao",
    "p",
    "r2",
    "n",
    "descartados",
    "referencia_tipo_pr",
    "n_ignorados",
)


def analyze_pilot_rq3(
    data: AnalysisInput,
    stats: StatisticalTests,
    charts: ChartRenderer,
    sink: AnalysisSink,
    *,
    logger: RunLogger,
) -> None:
    """Grava ``rq3_correlacao``, ``rq3_regressao`` e o gráfico ``rq3_sar_delta_relativo``.

    Usa só os PRs da subamostra com ``delta_i``. PRs da subamostra sem ``delta_relativo``
    ficam fora das análises que o usam e são contados em ``n_ignorados``. Quando a regressão
    não é estimável (``UnestimableRegression``), o motivo vai para o ``logger`` e a tabela
    fica só com o cabeçalho; as demais saídas são gravadas normalmente.
    """
    records = data.pr_metrics_of(None)
    by_delta_i = [(r, r.delta_i) for r in records if r.delta_i is not None]
    by_relative = [
        (r, r.delta_relative)
        for r in records
        if r.delta_i is not None and r.delta_relative is not None
    ]
    ignored = len(by_delta_i) - len(by_relative)
    correlation_rows = [
        _correlation_row(stats, "sar~delta_i", by_delta_i, 0),
        _correlation_row(stats, "sar~delta_relativo", by_relative, ignored),
    ]
    regression_rows = _regression_rows(stats, by_relative, ignored, logger)
    sink.table("rq3_correlacao", _CORRELATION_HEADER, correlation_rows)
    sink.table("rq3_regressao", _REGRESSION_HEADER, regression_rows)
    charts.render(_scatter(by_relative), sink.chart_path("rq3_sar_delta_relativo"))


def _correlation_row(
    stats: StatisticalTests, pair: str, observations: Sequence[_Observation], ignored: int
) -> list[Cell]:
    result = stats.spearman(
        [record.review_activity_score for record, _ in observations],
        [delta for _, delta in observations],
    )
    return [pair, result.rho, result.p_value, result.n, ignored]


def _regression_rows(
    stats: StatisticalTests,
    observations: Sequence[_Observation],
    ignored: int,
    logger: RunLogger,
) -> list[list[Cell]]:
    """Linhas da regressão; se ela não for estimável, registra o motivo e devolve nenhuma."""
    if not observations:
        return []
    records = [record for record, _ in observations]
    try:
        result = stats.ols(
            [delta for _, delta in observations],
            {
                "sar": [record.review_activity_score for record in records],
                "linhas_alteradas": [float(record.changed_lines) for record in records],
                "modulos_prop": [record.modules_ratio for record in records],
                "tipo_pr": [record.pr_type.value for record in records],
            },
        )
    except UnestimableRegression as error:
        logger.info(f"rq3: regression not estimable ({error}); table written with header only")
        return []
    return _term_rows(result, _reference_type(records, result), ignored)


def _reference_type(records: Sequence[PullRequestMetricsRecord], result: Regression) -> str | None:
    """Categoria de referência das dummies: a primeira em ordem alfabética entre as presentes."""
    types = {record.pr_type.value for record in records}
    if "tipo_pr" in result.dropped or len(types) < _MIN_TYPES_FOR_DUMMIES:
        return None
    return min(types)


def _term_rows(result: Regression, reference: str | None, ignored: int) -> list[list[Cell]]:
    dropped = ",".join(result.dropped) or None
    return [
        [
            term.name,
            term.coefficient,
            term.std_error,
            term.p_value,
            result.r_squared,
            result.n,
            dropped,
            reference,
            ignored,
        ]
        for term in result.terms
    ]


def _scatter(observations: Sequence[_Observation]) -> ScatterSpec:
    return ScatterSpec(
        title="SAR x variação relativa de instabilidade (ΔI relativo)",
        x_label="SAR",
        y_label="ΔI relativo",
        x=tuple(record.review_activity_score for record, _ in observations),
        y=tuple(delta for _, delta in observations),
        fit_line=True,
    )
