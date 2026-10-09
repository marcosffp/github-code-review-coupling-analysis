import math

import numpy
import pytest

from revarq.adapters.analysis.analysis_statistics import AnalysisStatistics
from revarq.application.analysis.context import AnalysisContext
from revarq.application.analysis.power_report import RqReport
from revarq.application.analysis.rq3 import analyze_rq3
from revarq.domain.errors import ContractViolation
from revarq.domain.inference.analysis_settings import AnalysisSettings
from revarq.domain.models.study_analysis_input import StudyAnalysisInput
from revarq.ports.analysis_sink import Cell
from revarq.ports.chart_renderer import ScatterSpec
from tests.fakes.fake_analysis import FakeAnalysisSink, FakeChartRenderer
from tests.fakes.pr_edge_builders import pr_edge_row
from tests.fakes.rq3_scenarios import Rq3Scenario, rq3_input
from tests.fakes.sar_builders import sar_row

_REPLICATES = 150
_Row = dict[str, Cell]


def _num(value: object) -> float:
    assert isinstance(value, int | float)
    return float(value)


def _context(replicates: int = _REPLICATES) -> AnalysisContext:
    return AnalysisContext(
        AnalysisStatistics(), AnalysisSettings(bootstrap_replicates=replicates), 42
    )


def _run(
    data: StudyAnalysisInput, context: AnalysisContext | None = None
) -> tuple[RqReport, FakeAnalysisSink, FakeChartRenderer]:
    charts, sink = FakeChartRenderer(), FakeAnalysisSink()
    report = analyze_rq3(data, context or _context(), charts, sink)
    return report, sink, charts


def _rows(sink: FakeAnalysisSink, table: str) -> list[_Row]:
    header, rows = sink.tables[table]
    return [dict(zip(header, row, strict=True)) for row in rows]


def _exposure(sink: FakeAnalysisSink) -> _Row:
    return next(r for r in _rows(sink, "rq3_principal") if r["termo"] == "sar_residual")


@pytest.fixture(scope="module")
def effect_run() -> tuple[RqReport, FakeAnalysisSink, FakeChartRenderer]:
    return _run(rq3_input(Rq3Scenario(effect=0.4)))


def test_a_known_effect_is_recovered_within_tolerance(
    effect_run: tuple[RqReport, FakeAnalysisSink, FakeChartRenderer],
) -> None:
    _, sink, _ = effect_run

    row = _exposure(sink)
    assert row["status"] == "ok"
    assert row["classe"] == "principal"
    assert row["coeficiente"] == pytest.approx(0.4, abs=0.12)
    assert _num(row["p"]) < 0.001
    assert row["n"] == 30 * 30
    assert row["n_repos"] == 30


def test_the_clustered_standard_error_is_larger_than_the_classic_one(
    effect_run: tuple[RqReport, FakeAnalysisSink, FakeChartRenderer],
) -> None:
    _, sink, _ = effect_run

    row = _exposure(sink)
    assert _num(row["erro_padrao_agrupado"]) > 1.5 * _num(row["erro_padrao_classico"])


def test_the_bootstrap_interval_covers_the_true_effect_and_is_reported(
    effect_run: tuple[RqReport, FakeAnalysisSink, FakeChartRenderer],
) -> None:
    _, sink, _ = effect_run

    row = _exposure(sink)
    assert row["bootstrap_status"] == "ok"
    assert row["bootstrap_validas"] == _REPLICATES
    assert _num(row["bootstrap_ic_baixo"]) < 0.4 < _num(row["bootstrap_ic_alto"])
    other = next(r for r in _rows(sink, "rq3_principal") if r["termo"] == "log_linhas")
    assert other["bootstrap_ic_baixo"] is None


def test_the_standardized_effect_follows_the_hand_formula(
    effect_run: tuple[RqReport, FakeAnalysisSink, FakeChartRenderer],
) -> None:
    _, sink, _ = effect_run
    data = rq3_input(Rq3Scenario(effect=0.4))
    residuals = [_num(p.sar_residual or 0) for p in data.pull_requests]
    edges = {(e.repo_id.value, e.pr_id): e for e in data.pr_edges}
    logs = [
        math.log1p(edges[(p.repo_id.value, p.pr_id)].churn_total or 0) for p in data.pull_requests
    ]
    mean_x, mean_y = sum(residuals) / len(residuals), sum(logs) / len(logs)
    sd_x = math.sqrt(sum((v - mean_x) ** 2 for v in residuals) / (len(residuals) - 1))
    sd_y = math.sqrt(sum((v - mean_y) ** 2 for v in logs) / (len(logs) - 1))

    row = _exposure(sink)

    assert _num(row["efeito_padronizado"]) == pytest.approx(_num(row["coeficiente"]) * sd_x / sd_y)


def test_the_coefficients_match_a_direct_least_squares_fit() -> None:
    data = rq3_input(Rq3Scenario(effect=0.4, repos=6, prs_per_repo=25))
    edges = {(e.repo_id.value, e.pr_id): e for e in data.pr_edges}
    prs = sorted(data.pull_requests, key=lambda p: (p.repo_id.value, p.pr_id))
    y = numpy.array([math.log1p(edges[(p.repo_id.value, p.pr_id)].churn_total or 0) for p in prs])
    x = numpy.array(
        [
            [1.0, p.sar_residual or 0.0, math.log1p(p.changed_lines), math.log1p(p.changed_files)]
            for p in prs
        ]
    )
    expected = numpy.linalg.lstsq(x, y, rcond=None)[0]

    _, sink, _ = _run(data)

    rows = {r["termo"]: r for r in _rows(sink, "rq3_principal")}
    assert _num(rows["sar_residual"]["coeficiente"]) == pytest.approx(expected[1], abs=1e-6)
    assert _num(rows["log_linhas"]["coeficiente"]) == pytest.approx(expected[2], abs=1e-6)
    assert _num(rows["log_arquivos"]["coeficiente"]) == pytest.approx(expected[3], abs=1e-6)
    assert rows["sar_residual"]["descartados"] == "n_modulos,tipo_pr"


def test_the_null_does_not_become_significant() -> None:
    _, sink, _ = _run(rq3_input(Rq3Scenario(effect=0.0, seed=5)))

    row = _exposure(sink)
    assert row["status"] == "ok"
    assert _num(row["p"]) > 0.05
    assert _num(row["ic95_baixo"]) < 0.0 < _num(row["ic95_alto"])
    assert _num(row["bootstrap_ic_baixo"]) < 0.0 < _num(row["bootstrap_ic_alto"])


def test_the_result_is_reproducible_and_does_not_depend_on_the_input_order() -> None:
    data = rq3_input(Rq3Scenario(effect=0.2, repos=6, prs_per_repo=30))
    shuffled = StudyAnalysisInput(
        tuple(reversed(data.pull_requests)), tuple(reversed(data.pr_edges)), ()
    )

    first_report, first, _ = _run(data)
    second_report, second, _ = _run(shuffled)

    assert first.tables == second.tables
    assert first_report == second_report


def test_secondary_models_cover_the_declared_list_and_are_exploratory() -> None:
    _, sink, _ = _run(rq3_input(Rq3Scenario(effect=0.3, repos=8, prs_per_repo=50)))

    rows = _rows(sink, "rq3_secundarias")
    models = {r["modelo"] for r in rows}
    assert models == {
        "duas_partes_logistica",
        "duas_partes_magnitude",
        "estrato_tamanho_pequeno",
        "estrato_tamanho_medio",
        "estrato_tamanho_grande",
        "interacao_sar_linguagem",
        "resposta_log1p_churn_entre",
        "resposta_log1p_churn_intra",
        "resposta_delta_fronteira",
    }
    assert {r["classe"] for r in rows} == {"exploratoria"}
    interaction = {r["termo"] for r in rows if r["modelo"] == "interacao_sar_linguagem"}
    assert "sar_residual_x_typescript" in interaction


def test_a_model_that_cannot_be_estimated_is_reported_by_status_not_by_exception() -> None:
    # nenhum PR muda arestas: a logística não tem variação na resposta
    data = rq3_input(Rq3Scenario(effect=0.3, repos=4, prs_per_repo=20))
    flat_edges = tuple(
        pr_edge_row(
            e.pr_id,
            "o/" + e.repo_id.value.split("__")[1],
            churn_total=0,
            churn_between=0,
            churn_within=0,
            boundary_delta=0,
            touched_modules=e.touched_modules,
        )
        for e in data.pr_edges
    )

    _, sink, _ = _run(StudyAnalysisInput(data.pull_requests, flat_edges, ()))

    logistic = [r for r in _rows(sink, "rq3_secundarias") if r["modelo"] == "duas_partes_logistica"]
    assert [r["status"] for r in logistic] != ["ok"]
    assert logistic[0]["coeficiente"] is None
    assert "rq3_robustez" in sink.tables


def test_robustness_refits_the_exposure_on_each_subset() -> None:
    _, sink, _ = _run(rq3_input(Rq3Scenario(effect=0.3)))

    rows = _rows(sink, "rq3_robustez")
    assert [r["modelo"] for r in rows] == [
        "sem_python",
        "sem_typescript",
        "sem_criacao_ou_remocao_de_modulo",
        "sem_prs_grandes",
        "so_revisados",
        "sem_bots",
        "sem_agentes_ia",
        "indice_sar",
        "indice_sar_minmax",
        "indice_sar_winsor",
    ]
    assert {r["classe"] for r in rows} == {"exploratoria"}
    without_large = next(r for r in rows if r["modelo"] == "sem_prs_grandes")
    assert without_large["termo"] == "sar_residual"
    assert _num(without_large["coeficiente"]) == pytest.approx(0.3, abs=0.15)


def test_power_row_matches_the_closed_forms() -> None:
    report, _, _ = _run(rq3_input(Rq3Scenario(effect=0.3, repos=10, prs_per_repo=40)))

    (row,) = report.power_rows
    # 10 repositórios de 40 PRs: (Σ n)² / Σ n² = 10, igual ao número de repositórios
    assert row[:2] == ["rq3", "ols_log1p_churn_total~sar_residual"]
    assert row[3:7] == [400, 10, 10.0, 10]
    z80, z90 = 1.959964 + 0.841621, 1.959964 + 1.281552
    assert row[7] == pytest.approx(math.tanh(z80 / math.sqrt(10 - 3)), abs=1e-4)
    assert row[8] == pytest.approx(math.tanh(z90 / math.sqrt(10 - 3)), abs=1e-4)
    assert row[9] == pytest.approx(math.tanh(z80 / math.sqrt(10 - 3)), abs=1e-4)
    assert row[10] == pytest.approx(math.tanh(z90 / math.sqrt(10 - 3)), abs=1e-4)
    assert row[11] == 0.15
    assert row[12] == "acima do corte"  # com 10 repositórios o rho mínimo conservador passa de 0,15
    assert row[-1] == "principal"


def test_the_construct_scale_divides_by_the_root_of_the_reliability() -> None:
    report, _, _ = _run(rq3_input(Rq3Scenario(effect=0.3, repos=10, prs_per_repo=60)))

    (row,) = report.power_rows
    rho, reliability, construct = row[13], row[16], row[17]
    assert _num(reliability) > 0
    assert _num(construct) == pytest.approx(_num(rho) / math.sqrt(_num(reliability)))
    assert row[20] in {"sim", "nao"}
    assert row[21] in {"sim", "nao"}


def test_the_reliability_rows_report_the_general_scope_and_each_language() -> None:
    report, _, _ = _run(rq3_input(Rq3Scenario(effect=0.3, repos=10, prs_per_repo=60)))

    scopes = [row[0] for row in report.reliability_rows]
    assert scopes == ["geral", "python", "typescript"]
    general = report.reliability_rows[0]
    assert general[3] == "ok"
    assert general[6] == 0.5
    assert general[7] in {"ok", "abaixo do corte"}
    assert general[-1] == "principal"


def test_a_single_repository_is_reported_by_status_and_the_other_tables_are_written() -> None:
    _, sink, charts = _run(rq3_input(Rq3Scenario(effect=0.3, repos=1, prs_per_repo=40)))

    (row,) = _rows(sink, "rq3_principal")
    assert row["status"] == "single_cluster"
    assert row["coeficiente"] is None
    assert "rq3_secundarias" in sink.tables
    assert isinstance(charts.rendered[0][0], ScatterSpec)


def test_prs_without_a_residual_or_without_an_ok_edge_row_are_left_out() -> None:
    data = rq3_input(Rq3Scenario(effect=0.3, repos=4, prs_per_repo=20))
    extra = sar_row(999, "o/r00", sar_residual=None)

    _, sink, _ = _run(StudyAnalysisInput((*data.pull_requests, extra), data.pr_edges, ()))

    assert _exposure(sink)["n"] == 4 * 20


def test_without_edge_rows_the_analysis_asks_for_the_edge_stage() -> None:
    data = rq3_input(Rq3Scenario(effect=0.3, repos=2, prs_per_repo=10))

    with pytest.raises(ContractViolation, match="pr_arestas"):
        _run(StudyAnalysisInput(data.pull_requests, (), ()))
