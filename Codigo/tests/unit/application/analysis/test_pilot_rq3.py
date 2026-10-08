from collections.abc import Mapping, Sequence
from dataclasses import replace

import pytest

from revarq.adapters.analysis.analysis_statistics import AnalysisStatistics
from revarq.application.analysis.pilot_rq3 import analyze_pilot_rq3
from revarq.domain.errors import ContractViolation
from revarq.domain.models.analysis_input import AnalysisInput
from revarq.domain.models.language import Language
from revarq.domain.models.pull_request_metrics_record import PullRequestMetricsRecord
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.ports.chart_renderer import ScatterSpec
from revarq.ports.statistical_tests import (
    Correlation,
    Regression,
    RegressionTerm,
    UnestimableRegression,
)
from tests.fakes.analysis_builders import pr_metrics
from tests.fakes.contract_builders import repo
from tests.fakes.fake_analysis import FakeAnalysisSink, FakeChartRenderer, FakeStatisticalTests
from tests.fakes.fake_run_logger import FakeRunLogger

_LANGUAGES = {repo("o/j"): Language.TYPESCRIPT, repo("o/p"): Language.PYTHON}


def _data(records: Sequence[PullRequestMetricsRecord]) -> AnalysisInput:
    return AnalysisInput(_LANGUAGES, tuple(records), (), ())


def _sample(count: int = 8) -> list[PullRequestMetricsRecord]:
    kinds = (PullRequestType.FEAT, PullRequestType.FIX)
    return [
        pr_metrics(
            pr_id,
            "o/j",
            sar=0.1 * pr_id,
            changed_lines=10 * pr_id + (pr_id % 3) * 7,
            modules_ratio=0.1 + 0.05 * (pr_id % 4),
            pr_type=kinds[pr_id % 2],
            delta_i=0.01 * pr_id,
            delta_relative=0.5 * pr_id,
        )
        for pr_id in range(1, count + 1)
    ]


def _run(
    records: Sequence[PullRequestMetricsRecord],
    stats: FakeStatisticalTests | AnalysisStatistics,
    logger: FakeRunLogger | None = None,
) -> tuple[FakeChartRenderer, FakeAnalysisSink]:
    charts, sink = FakeChartRenderer(), FakeAnalysisSink()
    analyze_pilot_rq3(_data(records), stats, charts, sink, logger=logger or FakeRunLogger())
    return charts, sink


def test_only_sample_pull_requests_with_delta_reach_the_statistics() -> None:
    outside_sample = pr_metrics(50, "o/j", sar=0.99)
    only_delta_i = pr_metrics(51, "o/p", sar=0.77, delta_i=0.3)
    stats = FakeStatisticalTests()

    _run([*_sample(3), outside_sample, only_delta_i], stats)

    assert stats.spearman_calls == [
        ([0.1, 0.2, 0.30000000000000004, 0.77], [0.01, 0.02, 0.03, 0.3]),
        ([0.1, 0.2, 0.30000000000000004], [0.5, 1.0, 1.5]),
    ]


def test_correlation_table_reports_rho_p_n_and_ignored_pull_requests() -> None:
    only_delta_i = pr_metrics(51, "o/p", sar=0.77, delta_i=0.3)
    stats = FakeStatisticalTests(spearman=lambda x, y: Correlation(0.25, 0.5, len(x)))

    _, sink = _run([*_sample(3), only_delta_i], stats)

    header, rows = sink.tables["rq3_correlacao"]
    assert header == ("par", "rho", "p", "n", "n_ignorados")
    assert rows == [
        ("sar~delta_i", 0.25, 0.5, 4, 0),
        ("sar~delta_relativo", 0.25, 0.5, 3, 1),
    ]


def test_regression_is_called_with_the_documented_model() -> None:
    stats = FakeStatisticalTests()
    records = _sample()

    _run(records, stats)

    ((y, predictors),) = stats.ols_calls
    assert y == [0.5 * pr_id for pr_id in range(1, 9)]
    assert list(predictors) == ["sar", "linhas_alteradas", "modulos_prop", "tipo_pr"]
    assert predictors["linhas_alteradas"] == [float(r.changed_lines) for r in records]
    assert predictors["modulos_prop"] == [r.modules_ratio for r in records]
    assert predictors["tipo_pr"] == ["fix", "feat"] * 4


def test_regression_table_has_a_row_per_term() -> None:
    def ols(y: Sequence[float], predictors: Mapping[str, Sequence[float | str]]) -> Regression:
        terms = (RegressionTerm("intercept", 1.5, 0.2, 0.01), RegressionTerm("sar", 2.0, 0.5, 0.03))
        return Regression(terms, 0.75, len(y), ("modulos_prop",))

    _, sink = _run(_sample(), FakeStatisticalTests(ols=ols))

    header, rows = sink.tables["rq3_regressao"]
    assert header == (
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
    assert rows == [
        ("intercept", 1.5, 0.2, 0.01, 0.75, 8, "modulos_prop", "feat", 0),
        ("sar", 2.0, 0.5, 0.03, 0.75, 8, "modulos_prop", "feat", 0),
    ]


def test_reference_category_is_the_first_alphabetical_one_present() -> None:
    only_fix_and_refactor = [
        pr_metrics(
            pr_id, "o/j", sar=0.1 * pr_id, pr_type=kind, delta_i=0.1, delta_relative=0.5 * pr_id
        )
        for pr_id, kind in enumerate([PullRequestType.REFACTOR, PullRequestType.FIX] * 3, start=1)
    ]

    def ols(y: Sequence[float], predictors: Mapping[str, Sequence[float | str]]) -> Regression:
        return Regression((RegressionTerm("intercept", 1.0, 0.1, 0.2),), 0.5, len(y), ())

    _, sink = _run(only_fix_and_refactor, FakeStatisticalTests(ols=ols))

    assert sink.tables["rq3_regressao"][1][0][7] == "fix"


def test_reference_category_is_empty_when_the_type_column_was_dropped() -> None:
    def ols(y: Sequence[float], predictors: Mapping[str, Sequence[float | str]]) -> Regression:
        return Regression((RegressionTerm("intercept", 1.0, 0.1, 0.2),), 0.5, len(y), ("tipo_pr",))

    _, sink = _run(_sample(), FakeStatisticalTests(ols=ols))

    assert sink.tables["rq3_regressao"][1][0][7] is None


def test_scatter_uses_sar_and_relative_delta_with_a_fit_line() -> None:
    charts, _ = _run(_sample(3), FakeStatisticalTests())

    ((spec, target),) = charts.rendered
    assert str(target) == "/fake/rq3_sar_delta_relativo.png"
    assert isinstance(spec, ScatterSpec)
    assert spec.x == (0.1, 0.2, 0.30000000000000004)
    assert spec.y == (0.5, 1.0, 1.5)
    assert spec.fit_line


def test_without_sample_pull_requests_tables_are_empty_and_nothing_fails() -> None:
    stats = FakeStatisticalTests()

    charts, sink = _run([pr_metrics(1, "o/j")], stats)

    assert sink.tables["rq3_correlacao"][1] == [
        ("sar~delta_i", None, None, 0, 0),
        ("sar~delta_relativo", None, None, 0, 0),
    ]
    assert sink.tables["rq3_regressao"][1] == []
    assert stats.ols_calls == []
    assert len(charts.rendered) == 1


def _unestimable(y: Sequence[float], predictors: Mapping[str, Sequence[float | str]]) -> Regression:
    raise UnestimableRegression("scripted reason")


def test_unestimable_regression_is_logged_and_everything_else_is_still_written() -> None:
    logger = FakeRunLogger()

    charts, sink = _run(_sample(4), FakeStatisticalTests(ols=_unestimable), logger)

    assert sink.tables["rq3_regressao"][1] == []
    assert sink.tables["rq3_regressao"][0][0] == "termo"
    assert sink.tables["rq3_correlacao"][1][1][3] == 4
    assert len(charts.rendered) == 1
    assert len(logger.infos) == 1
    assert "scripted reason" in logger.infos[0]
    assert "rq3" in logger.infos[0]


def test_other_contract_violations_are_not_swallowed() -> None:
    def broken(y: Sequence[float], predictors: Mapping[str, Sequence[float | str]]) -> Regression:
        raise ContractViolation("malformed")

    with pytest.raises(ContractViolation):
        _run(_sample(), FakeStatisticalTests(ols=broken))


def test_constant_response_does_not_abort_with_real_statistics() -> None:
    records = [replace(record, delta_relative=0.7) for record in _sample(8)]
    logger = FakeRunLogger()

    charts, sink = _run(records, AnalysisStatistics(), logger)

    assert sink.tables["rq3_regressao"][1] == []
    assert [row[3] for row in sink.tables["rq3_correlacao"][1]] == [8, 8]
    assert sink.tables["rq3_correlacao"][1][1][1] is None
    assert len(charts.rendered) == 1
    assert "constant" in logger.infos[0]


def test_collinear_predictors_do_not_abort_with_real_statistics() -> None:
    # linhas_alteradas = 100 * sar em todos os PRs: colinearidade perfeita.
    records = [
        pr_metrics(
            pr_id,
            "o/j",
            sar=0.01 * pr_id,
            changed_lines=pr_id,
            modules_ratio=0.1 + 0.05 * (pr_id % 4),
            pr_type=PullRequestType.FEAT if pr_id % 2 else PullRequestType.FIX,
            delta_i=0.1 * (pr_id % 5),
            delta_relative=0.3 * (pr_id % 7) + 0.1,
        )
        for pr_id in range(1, 13)
    ]
    logger = FakeRunLogger()

    charts, sink = _run(records, AnalysisStatistics(), logger)

    assert sink.tables["rq3_regressao"][1] == []
    assert sink.tables["rq3_correlacao"][1][0][3] == 12
    assert len(charts.rendered) == 1
    assert "collinear" in logger.infos[0]


def test_real_statistics_give_the_hand_computed_spearman() -> None:
    # SAR crescente 0,1..0,5; delta_i decrescente 5..1 (rho = -1: postos invertidos);
    # delta_relativo crescente 0,1; 0,2; 0,4; 0,8; 1,6 (rho = +1: mesmos postos).
    records = [
        pr_metrics(
            index + 1,
            "o/j",
            sar=0.1 * (index + 1),
            delta_i=5.0 - index,
            delta_relative=0.1 * 2**index,
        )
        for index in range(5)
    ]

    _, sink = _run(records, AnalysisStatistics())

    _, rows = sink.tables["rq3_correlacao"]
    assert rows[0][1] == pytest.approx(-1.0, abs=1e-12)
    assert rows[1][1] == pytest.approx(1.0, abs=1e-12)
    assert (rows[0][3], rows[1][3]) == (5, 5)


def test_real_regression_recovers_known_coefficients() -> None:
    # delta_relativo = 0,5 + 2*sar + 0,01*linhas + 0,3*modulos + 0,4*[tipo = fix] (sem erro).
    records = [_with_exact_relative(record) for record in _sample(10)]

    _, sink = _run(records, AnalysisStatistics())

    _, rows = sink.tables["rq3_regressao"]
    coefficients = {row[0]: row[1] for row in rows}
    assert list(coefficients) == [
        "intercept",
        "sar",
        "linhas_alteradas",
        "modulos_prop",
        "tipo_pr_fix",
    ]
    assert coefficients == pytest.approx(
        {
            "intercept": 0.5,
            "sar": 2.0,
            "linhas_alteradas": 0.01,
            "modulos_prop": 0.3,
            "tipo_pr_fix": 0.4,
        },
        abs=1e-8,
    )
    assert rows[0][4] == pytest.approx(1.0, abs=1e-9)
    assert rows[0][5] == 10


def _with_exact_relative(record: PullRequestMetricsRecord) -> PullRequestMetricsRecord:
    relative = (
        0.5
        + 2.0 * record.review_activity_score
        + 0.01 * record.changed_lines
        + 0.3 * record.modules_ratio
        + (0.4 if record.pr_type is PullRequestType.FIX else 0.0)
    )
    return replace(record, delta_relative=relative)
