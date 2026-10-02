from collections.abc import Sequence

import pytest

from revarq.adapters.analysis.analysis_statistics import AnalysisStatistics
from revarq.application.analysis.analysis_input import AnalysisInput
from revarq.application.analysis.rq4 import analyze_rq4
from revarq.domain.models.language import Language
from revarq.domain.models.release_metrics_record import ReleaseMetricsRecord
from revarq.ports.chart_renderer import ScatterSpec
from revarq.ports.statistical_tests import Regression, RegressionTerm, UnestimableRegression
from tests.fakes.analysis_builders import release_metrics_record
from tests.fakes.contract_builders import repo
from tests.fakes.fake_analysis import FakeAnalysisSink, FakeChartRenderer, FakeStatisticalTests
from tests.fakes.fake_run_logger import FakeRunLogger

_LANGUAGES = {
    repo("o/j"): Language.JAVA,
    repo("o/p"): Language.PYTHON,
    repo("o/t"): Language.TYPESCRIPT,
}


def _repo_releases(
    name: str, sars: Sequence[float], deltas: Sequence[float]
) -> list[ReleaseMetricsRecord]:
    """R0 sem ΔI nem SAR, como no pipeline, seguida de uma release por par."""
    first = release_metrics_record(0, name, delta_i_release=None, mean_sar_period=None)
    pairs = [
        release_metrics_record(position, name, delta_i_release=delta, mean_sar_period=sar)
        for position, (sar, delta) in enumerate(zip(sars, deltas, strict=True), start=1)
    ]
    return [first, *pairs]


def _data(records: Sequence[ReleaseMetricsRecord]) -> AnalysisInput:
    return AnalysisInput(_LANGUAGES, (), tuple(records), ())


def _run(
    records: Sequence[ReleaseMetricsRecord],
    stats: FakeStatisticalTests | AnalysisStatistics,
    logger: FakeRunLogger | None = None,
) -> tuple[FakeStatisticalTests | AnalysisStatistics, FakeChartRenderer, FakeAnalysisSink]:
    charts, sink = FakeChartRenderer(), FakeAnalysisSink()
    analyze_rq4(_data(records), stats, charts, sink, logger=logger or FakeRunLogger())
    return stats, charts, sink


_JAVA = _repo_releases("o/j", [0.1, 0.2, 0.3, 0.4], [0.5, 0.1, 0.3, 0.2])
_PYTHON = _repo_releases("o/p", [0.15, 0.45, 0.65], [0.15, 0.25, 0.35])


def test_correlation_by_scope_matches_hand_computed_rho() -> None:
    # java: postos de sar 1..4, de delta 4,1,3,2 -> d = -3,1,0,2; soma d2 = 14;
    #   rho = 1 - 6*14/(4*15) = -0,4.
    # python: relação crescente perfeita -> rho = 1.
    # geral (7 pares sem empates): postos de delta na ordem do sar = 7,2,1,5,3,4,6;
    #   d = -6,0,2,-1,2,2,1; soma d2 = 50; rho = 1 - 6*50/(7*48) = 0,107143.
    _, _, sink = _run(_JAVA + _PYTHON, AnalysisStatistics())

    header, rows = sink.tables["rq4_correlacao"]
    assert header == ("escopo", "rho", "p", "n", "n_ignorados")
    scopes = [row[0] for row in rows]
    assert scopes == ["geral", "java", "python", "typescript"]
    assert rows[0][1] == pytest.approx(1 - 300 / 336, abs=1e-12)
    assert rows[1][1] == pytest.approx(-0.4, abs=1e-12)
    assert rows[2][1] == pytest.approx(1.0, abs=1e-12)
    assert [row[3] for row in rows] == [7, 4, 3, 0]


def test_releases_without_both_values_are_counted_as_ignored() -> None:
    only_sar = release_metrics_record(9, "o/j", delta_i_release=None, mean_sar_period=0.9)
    only_delta = release_metrics_record(8, "o/j", delta_i_release=0.9, mean_sar_period=None)

    _, _, sink = _run(_JAVA + _PYTHON + [only_sar, only_delta], FakeStatisticalTests())

    _, rows = sink.tables["rq4_correlacao"]
    # java: R0 + 2 incompletas; python: R0; geral: soma; typescript: sem releases.
    assert [row[4] for row in rows] == [4, 3, 1, 0]


def test_only_complete_pairs_reach_the_statistics_in_release_order() -> None:
    stats = FakeStatisticalTests()

    _run(_JAVA, stats)

    assert stats.spearman_calls[0] == ([0.1, 0.2, 0.3, 0.4], [0.5, 0.1, 0.3, 0.2])


def test_scope_without_pairs_has_n_zero_and_no_rho() -> None:
    _, _, sink = _run([], FakeStatisticalTests())

    _, rows = sink.tables["rq4_correlacao"]
    assert rows == [
        ("geral", None, None, 0, 0),
        ("java", None, None, 0, 0),
        ("python", None, None, 0, 0),
        ("typescript", None, None, 0, 0),
    ]
    assert sink.tables["rq4_regressao"][1] == []


def test_regression_recovers_an_exact_line() -> None:
    # delta = 0,1 + 0,5 * sar sem erro -> intercepto 0,1; inclinação 0,5; R2 = 1.
    sars = [0.1, 0.2, 0.3, 0.4, 0.5]
    records = _repo_releases("o/j", sars, [0.1 + 0.5 * sar for sar in sars])

    _, _, sink = _run(records, AnalysisStatistics())

    header, rows = sink.tables["rq4_regressao"]
    assert header == ("termo", "coeficiente", "erro_padrao", "p", "r2", "n")
    assert [row[0] for row in rows] == ["intercept", "sar_medio_periodo"]
    assert rows[0][1] == pytest.approx(0.1, abs=1e-9)
    assert rows[1][1] == pytest.approx(0.5, abs=1e-9)
    assert rows[0][4] == pytest.approx(1.0, abs=1e-9)
    assert rows[0][5] == 5


def test_regression_uses_the_documented_model_and_fills_one_row_per_term() -> None:
    def ols(y: Sequence[float], predictors: object) -> Regression:
        return Regression((RegressionTerm("intercept", 1.0, 0.1, 0.2),), 0.5, len(y), ())

    stats = FakeStatisticalTests(ols=ols)

    _, _, sink = _run(_JAVA, stats)

    assert stats.ols_calls == [([0.5, 0.1, 0.3, 0.2], {"sar_medio_periodo": [0.1, 0.2, 0.3, 0.4]})]
    assert sink.tables["rq4_regressao"][1] == [("intercept", 1.0, 0.1, 0.2, 0.5, 4)]


def test_release_whose_previous_release_is_missing_is_not_a_pair() -> None:
    # R6 tem SAR e delta, mas não há R5 nos dados: o delta não seria ASI(R6) - ASI(R5).
    orphan = release_metrics_record(6, "o/j", delta_i_release=0.9, mean_sar_period=0.9)
    stats = FakeStatisticalTests()

    _, _, sink = _run([*_JAVA, orphan], stats)

    assert stats.spearman_calls[0] == ([0.1, 0.2, 0.3, 0.4], [0.5, 0.1, 0.3, 0.2])
    _, rows = sink.tables["rq4_correlacao"]
    assert rows[1][3:] == (4, 2)  # n = 4; ignoradas = R0 e R6


def _unestimable(y: Sequence[float], predictors: object) -> Regression:
    raise UnestimableRegression("scripted reason")


def test_unestimable_regression_is_logged_and_the_rest_is_still_written() -> None:
    logger = FakeRunLogger()

    _, charts, sink = _run(_JAVA, FakeStatisticalTests(ols=_unestimable), logger)

    assert sink.tables["rq4_regressao"][1] == []
    assert sink.tables["rq4_regressao"][0][0] == "termo"
    assert sink.tables["rq4_correlacao"][1][0][3] == 4
    assert len(charts.rendered) == 1
    assert len(logger.infos) == 1
    assert "scripted reason" in logger.infos[0]
    assert "rq4" in logger.infos[0]


@pytest.mark.parametrize(
    ("sars", "deltas", "reason"),
    [
        ([0.3, 0.3, 0.3, 0.3], [0.1, 0.2, 0.3, 0.4], "no variable predictors"),
        ([0.1, 0.2, 0.3, 0.4], [0.2, 0.2, 0.2, 0.2], "constant"),
        ([0.1, 0.2], [0.1, 0.4], "observations"),
    ],
    ids=["constant-sar", "constant-delta", "two-pairs"],
)
def test_degenerate_data_does_not_abort_with_real_statistics(
    sars: list[float], deltas: list[float], reason: str
) -> None:
    logger = FakeRunLogger()

    _, charts, sink = _run(_repo_releases("o/j", sars, deltas), AnalysisStatistics(), logger)

    assert sink.tables["rq4_regressao"][1] == []
    assert sink.tables["rq4_correlacao"][1][0][3] == len(sars)
    assert len(charts.rendered) == 1
    assert reason in logger.infos[0]


def test_scatter_plots_the_pairs_with_a_fit_line() -> None:
    _, charts, _ = _run(_JAVA, FakeStatisticalTests())

    ((spec, target),) = charts.rendered
    assert str(target) == "/fake/rq4_sar_delta_release.png"
    assert isinstance(spec, ScatterSpec)
    assert spec.x == (0.1, 0.2, 0.3, 0.4)
    assert spec.y == (0.5, 0.1, 0.3, 0.2)
    assert spec.fit_line
