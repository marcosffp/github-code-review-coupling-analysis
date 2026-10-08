import math

import numpy
import pytest
from statsmodels.regression.linear_model import OLS

from revarq.adapters.analysis.analysis_statistics import AnalysisStatistics
from revarq.adapters.analysis.statsmodels_mixed import StatsmodelsMixedModels
from revarq.application.analysis.context import AnalysisContext
from revarq.application.analysis.growth_units import eligible_units, lagged_units, sixty_day_units
from revarq.application.analysis.power_report import RqReport
from revarq.application.analysis.rq4 import analyze_rq4
from revarq.domain.errors import ContractViolation
from revarq.domain.inference.analysis_settings import AnalysisSettings
from revarq.domain.models.study_analysis_input import StudyAnalysisInput
from revarq.ports.analysis_sink import Cell
from revarq.ports.chart_renderer import ScatterSpec
from tests.fakes.fake_analysis import FakeAnalysisSink, FakeChartRenderer
from tests.fakes.rq4_scenarios import Rq4Scenario, rq4_input

_Row = dict[str, Cell]
_Run = tuple[RqReport, FakeAnalysisSink, FakeChartRenderer]


def _num(value: object) -> float:
    assert isinstance(value, int | float)
    return float(value)


def _context(**settings: object) -> AnalysisContext:
    values: dict[str, object] = {"bootstrap_replicates": 100, **settings}
    return AnalysisContext(AnalysisStatistics(), AnalysisSettings(**values), 42)  # type: ignore[arg-type]


def _run(data: StudyAnalysisInput, context: AnalysisContext | None = None) -> _Run:
    charts, sink = FakeChartRenderer(), FakeAnalysisSink()
    report = analyze_rq4(data, context or _context(), charts, sink)
    return report, sink, charts


def _rows(sink: FakeAnalysisSink, table: str) -> list[_Row]:
    header, rows = sink.tables[table]
    return [dict(zip(header, row, strict=True)) for row in rows]


def _exposure(sink: FakeAnalysisSink, table: str = "rq4_principal") -> _Row:
    return next(r for r in _rows(sink, table) if r["termo"] == "sar_encolhido")


@pytest.fixture(scope="module")
def effect_run() -> _Run:
    return _run(rq4_input(Rq4Scenario(effect=0.5)))


def test_a_known_effect_is_recovered_by_the_mixed_model(effect_run: _Run) -> None:
    _, sink, _ = effect_run

    row = _exposure(sink)
    assert row["status"] in {"ok", "singular"}
    assert row["classe"] == "principal"
    assert row["modelo"] == "principal"
    assert _num(row["coeficiente"]) == pytest.approx(0.5, abs=0.1)
    assert _num(row["p"]) < 0.001
    assert row["n_repos"] == 24
    assert row["n_modulos"] == 24 * 4


def test_the_null_does_not_become_significant() -> None:
    _, sink, _ = _run(rq4_input(Rq4Scenario(effect=0.0, seed=8)))

    row = _exposure(sink)
    assert _num(row["p"]) > 0.05
    assert _num(row["ic95_baixo"]) < 0.0 < _num(row["ic95_alto"])
    assert _num(row["bootstrap_ic_baixo"]) < 0.0 < _num(row["bootstrap_ic_alto"])


def test_units_below_the_minimum_of_prs_are_left_out() -> None:
    data = rq4_input(Rq4Scenario(effect=0.5))
    expected = len(eligible_units(data.module_windows, 3))
    below = sum(1 for u in data.module_windows if u.prs_count < 3 and u.relative_growth is not None)

    _, sink, _ = _run(data)

    assert below > 0
    assert _exposure(sink)["n"] == expected
    assert expected < len(data.module_windows)


def test_the_minimum_comes_from_the_settings() -> None:
    data = rq4_input(Rq4Scenario(effect=0.5))

    _, sink, _ = _run(data, _context(min_prs_per_unit=6))

    assert _exposure(sink)["n"] == len(eligible_units(data.module_windows, 6))


def test_growth_is_clipped_at_the_percentiles_before_the_fit() -> None:
    data = rq4_input(Rq4Scenario(effect=0.5, outliers=6))
    units = eligible_units(data.module_windows, 3)
    growth = numpy.array([u.growth for u in units])
    low, high = numpy.percentile(growth, [1, 99])
    clipped = numpy.clip(growth, low, high)
    direct = StatsmodelsMixedModels().fit_mixed(
        list(clipped),
        {"sar_encolhido": [u.sar for u in units]},
        [u.repo_id for u in units],
        [u.module for u in units],
    )

    _, sink, _ = _run(data)

    assert growth.max() > 100  # sem o corte, os valores absurdos dominariam
    row = _exposure(sink)
    expected = direct.term("sar_encolhido")
    assert expected is not None
    assert _num(row["coeficiente"]) == pytest.approx(expected.coefficient, abs=1e-6)
    assert _num(row["erro_padrao"]) == pytest.approx(expected.std_error, abs=1e-6)
    assert _num(row["coeficiente"]) == pytest.approx(0.5, abs=0.15)


def test_the_clip_percentiles_come_from_the_settings() -> None:
    data = rq4_input(Rq4Scenario(effect=0.5, outliers=6))

    _, tight, _ = _run(data, _context(growth_clip_percentiles=(10.0, 90.0)))
    _, default, _ = _run(data)

    assert _exposure(tight)["coeficiente"] != _exposure(default)["coeficiente"]


def test_the_bootstrap_interval_covers_the_true_effect_and_is_reproducible(
    effect_run: _Run,
) -> None:
    _, sink, _ = effect_run
    _, again, _ = _run(rq4_input(Rq4Scenario(effect=0.5)))

    row = _exposure(sink)
    assert row["bootstrap_status"] == "ok"
    assert row["bootstrap_validas"] == 100
    assert _num(row["bootstrap_ic_baixo"]) < 0.5 < _num(row["bootstrap_ic_alto"])
    assert sink.tables == again.tables


def test_the_secondary_analyses_cover_the_declared_list(effect_run: _Run) -> None:
    _, sink, _ = effect_run
    data = rq4_input(Rq4Scenario(effect=0.5))

    rows = _rows(sink, "rq4_secundarias")
    assert [r["modelo"] for r in rows] == [
        "janelas_60_dias",
        "minimo_2_prs",
        "minimo_5_prs",
        "defasagem_1_janela",
        "sem_tres_maiores_crescimentos",
    ]
    assert {r["classe"] for r in rows} == {"exploratoria"}
    by_model = {r["modelo"]: r for r in rows}
    assert by_model["minimo_2_prs"]["n"] == len(eligible_units(data.module_windows, 2))
    assert by_model["minimo_5_prs"]["n"] == len(eligible_units(data.module_windows, 5))
    assert by_model["defasagem_1_janela"]["n"] == len(lagged_units(data.module_windows, 3))
    assert by_model["janelas_60_dias"]["n"] == len(sixty_day_units(data.module_windows, 3))
    main_n = len(eligible_units(data.module_windows, 3))
    assert by_model["sem_tres_maiores_crescimentos"]["n"] == main_n - 3


def test_the_lag_model_recovers_an_effect_that_runs_through_the_previous_window() -> None:
    data = rq4_input(Rq4Scenario(effect=0.5, lagged=True))

    _, sink, _ = _run(data)

    lag = next(r for r in _rows(sink, "rq4_secundarias") if r["modelo"] == "defasagem_1_janela")
    assert lag["termo"] == "sar_encolhido"
    assert _num(lag["coeficiente"]) == pytest.approx(0.5, abs=0.12)
    # o SAR da própria janela não explica o crescimento
    assert abs(_num(_exposure(sink)["coeficiente"])) < 0.15


def test_robustness_puts_the_classic_error_beside_the_clustered_one(effect_run: _Run) -> None:
    _, sink, _ = effect_run

    rows = _rows(sink, "rq4_robustez")
    assert [r["modelo"] for r in rows if r["termo"] == "sar_encolhido"] == [
        "ols_agrupado_repositorio",
        "sem_python",
        "sem_typescript",
    ]
    ols = _exposure(sink, "rq4_robustez")
    assert _num(ols["erro_padrao"]) > 0
    assert _num(ols["erro_padrao_classico"]) > 0
    assert {r["classe"] for r in rows} == {"exploratoria"}


def test_robustness_ols_matches_a_direct_fit_with_clustered_errors() -> None:
    data = rq4_input(Rq4Scenario(effect=0.5, repos=12))
    units = eligible_units(data.module_windows, 3)
    growth = numpy.array([u.growth for u in units])
    clipped = numpy.clip(growth, *numpy.percentile(growth, [1, 99]))
    codes = numpy.unique([u.repo_id for u in units], return_inverse=True)[1]
    exog = numpy.column_stack([numpy.ones(len(units)), [u.sar for u in units]])
    direct = OLS(clipped, exog).fit(cov_type="cluster", cov_kwds={"groups": codes})

    _, sink, _ = _run(data)

    row = _exposure(sink, "rq4_robustez")
    assert _num(row["coeficiente"]) == pytest.approx(float(direct.params[1]), abs=1e-6)
    assert _num(row["erro_padrao_classico"]) == pytest.approx(
        float(OLS(clipped, exog).fit().bse[1]), abs=1e-6
    )


def test_power_uses_the_units_per_repository_and_the_reliability_of_the_pr_data() -> None:
    data = rq4_input(Rq4Scenario(effect=0.5, with_prs=True))
    units = eligible_units(data.module_windows, 3)

    report, _, _ = _run(data)

    (row,) = report.power_rows
    assert row[:2] == ["rq4", "misto_crescimento_relativo~sar_encolhido"]
    assert row[3] == len(units)
    assert row[4] == 24
    assert row[9] == pytest.approx(math.tanh((1.959964 + 0.841621) / math.sqrt(24 - 3)), abs=1e-4)
    assert report.reliability_rows[0][0] == "geral"
    assert row[-1] == "principal"


def test_without_pr_data_the_power_is_still_reported_without_the_construct_scale() -> None:
    report, _, _ = _run(rq4_input(Rq4Scenario(effect=0.5)))

    (row,) = report.power_rows
    assert row[16] is None
    assert row[17:20] == [None, None, None]
    assert report.reliability_rows[0][3] == "insufficient_units"


def test_a_single_repository_is_reported_by_status_and_the_other_tables_are_written() -> None:
    _, sink, charts = _run(rq4_input(Rq4Scenario(effect=0.5, repos=1)))

    (row,) = _rows(sink, "rq4_principal")
    assert row["status"] == "single_group"
    assert row["coeficiente"] is None
    assert {"rq4_secundarias", "rq4_robustez"} <= set(sink.tables)
    assert isinstance(charts.rendered[0][0], ScatterSpec)


def test_a_minimum_nobody_reaches_gives_a_status_row_not_an_exception() -> None:
    _, sink, _ = _run(rq4_input(Rq4Scenario(effect=0.5)), _context(min_prs_per_unit=500))

    (row,) = _rows(sink, "rq4_principal")
    assert row["status"] == "insufficient_data"
    assert row["n"] == 0


def test_the_result_does_not_depend_on_the_input_order() -> None:
    data = rq4_input(Rq4Scenario(effect=0.5, repos=12))
    shuffled = StudyAnalysisInput((), (), tuple(reversed(data.module_windows)))

    _, first, _ = _run(data)
    _, second, _ = _run(shuffled)

    assert first.tables == second.tables


def test_without_module_windows_the_analysis_asks_for_compute_metrics() -> None:
    with pytest.raises(ContractViolation, match="metricas_modulo_janela"):
        _run(StudyAnalysisInput((), (), ()))
