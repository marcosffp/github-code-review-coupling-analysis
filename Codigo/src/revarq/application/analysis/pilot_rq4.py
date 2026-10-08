"""RQ4 do piloto (exploratória): SAR médio do período contra o ΔI da release."""

from collections.abc import Sequence

from revarq.application.analysis.scopes import Scope, scopes_of
from revarq.domain.models.analysis_input import AnalysisInput
from revarq.domain.models.language import Language
from revarq.ports.analysis_sink import AnalysisSink, Cell
from revarq.ports.chart_renderer import ChartRenderer, ScatterSpec
from revarq.ports.run_logger import RunLogger
from revarq.ports.statistical_tests import StatisticalTests, UnestimableRegression

__all__ = ["analyze_pilot_rq4"]

type _Pair = tuple[float, float]

_CORRELATION_HEADER = ("escopo", "rho", "p", "n", "n_ignorados")
_REGRESSION_HEADER = ("termo", "coeficiente", "erro_padrao", "p", "r2", "n")


def analyze_pilot_rq4(
    data: AnalysisInput,
    stats: StatisticalTests,
    charts: ChartRenderer,
    sink: AnalysisSink,
    *,
    logger: RunLogger,
) -> None:
    """Grava ``rq4_correlacao``, ``rq4_regressao`` e o gráfico ``rq4_sar_delta_release``.

    Os pares são as releases com ``sar_medio_periodo`` e ``delta_i_release`` presentes e cuja
    release anterior existe nos dados (só assim ``delta_i_release`` é ASI(r) - ASI(r-1)); as
    demais (como R0) são contadas em ``n_ignorados``. Se a regressão não for estimável, o motivo
    vai para o ``logger`` e a tabela fica só com o cabeçalho; as outras saídas são gravadas.
    """
    correlation_rows = [_correlation_row(data, stats, scope) for scope in scopes_of(data)]
    pairs = _pairs(data, None)
    regression_rows = _regression_rows(stats, pairs, logger)
    sink.table("rq4_correlacao", _CORRELATION_HEADER, correlation_rows)
    sink.table("rq4_regressao", _REGRESSION_HEADER, regression_rows)
    charts.render(_scatter(pairs), sink.chart_path("rq4_sar_delta_release"))


def _pairs(data: AnalysisInput, language: Language | None) -> list[_Pair]:
    present = {
        (record.repo_id.value, record.release_index.position) for record in data.release_metrics
    }
    return [
        (record.mean_sar_period, record.delta_i_release)
        for record in data.release_metrics_of(language)
        if record.mean_sar_period is not None
        and record.delta_i_release is not None
        and (record.repo_id.value, record.release_index.position - 1) in present
    ]


def _correlation_row(data: AnalysisInput, stats: StatisticalTests, scope: Scope) -> list[Cell]:
    pairs = _pairs(data, scope.language)
    ignored = len(data.release_metrics_of(scope.language)) - len(pairs)
    result = stats.spearman([sar for sar, _ in pairs], [delta for _, delta in pairs])
    return [scope.label, result.rho, result.p_value, result.n, ignored]


def _regression_rows(
    stats: StatisticalTests, pairs: Sequence[_Pair], logger: RunLogger
) -> list[list[Cell]]:
    """OLS de ``delta_i_release ~ sar_medio_periodo``; se não for estimável, registra e omite."""
    if not pairs:
        return []
    try:
        result = stats.ols(
            [delta for _, delta in pairs], {"sar_medio_periodo": [sar for sar, _ in pairs]}
        )
    except UnestimableRegression as error:
        logger.info(f"rq4: regression not estimable ({error}); table written with header only")
        return []
    return [
        [term.name, term.coefficient, term.std_error, term.p_value, result.r_squared, result.n]
        for term in result.terms
    ]


def _scatter(pairs: Sequence[_Pair]) -> ScatterSpec:
    return ScatterSpec(
        title="SAR médio do período x ΔI da release",
        x_label="SAR médio do período",
        y_label="ΔI da release",
        x=tuple(sar for sar, _ in pairs),
        y=tuple(delta for _, delta in pairs),
        fit_line=True,
    )
