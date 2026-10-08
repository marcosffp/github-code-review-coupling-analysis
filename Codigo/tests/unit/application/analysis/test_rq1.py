import pytest

from revarq.application.analysis.rq1 import analyze_rq1
from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.pull_request_sar_record import PullRequestSarRecord
from revarq.domain.models.study_analysis_input import StudyAnalysisInput
from revarq.ports.analysis_sink import Cell
from revarq.ports.chart_renderer import HistogramSpec
from tests.fakes.fake_analysis import FakeAnalysisSink, FakeChartRenderer, FakeStatisticalTests
from tests.fakes.sar_builders import sar_row


def _rows() -> tuple[PullRequestSarRecord, ...]:
    # dez PRs: o/a (python) tem 1..6 e o/b (typescript) tem 7..10, SAR = índice / 10
    rows = [
        sar_row(i, "o/a", review_activity_score=i / 10, sar_minmax=i / 10, sar_winsor=i / 10)
        for i in range(1, 7)
    ]
    rows += [
        sar_row(
            i,
            "o/b",
            language=Language.TYPESCRIPT,
            review_activity_score=i / 10,
            sar_minmax=i / 10,
            sar_winsor=i / 10,
        )
        for i in range(7, 11)
    ]
    return tuple(rows)


def _data(rows: tuple[PullRequestSarRecord, ...] | None = None) -> StudyAnalysisInput:
    return StudyAnalysisInput(rows or _rows(), (), ())


def _run(
    data: StudyAnalysisInput,
) -> tuple[FakeChartRenderer, FakeAnalysisSink]:
    charts, sink = FakeChartRenderer(), FakeAnalysisSink()
    analyze_rq1(data, FakeStatisticalTests(), charts, sink)
    return charts, sink


def _concentration(sink: FakeAnalysisSink) -> dict[tuple[Cell, ...], tuple[Cell, ...]]:
    _, rows = sink.tables["rq1_concentracao"]
    return {row[:3]: row[3:] for row in rows}


def test_concentration_of_the_top_fifth_matches_the_hand_calculation() -> None:
    _, sink = _run(_data())

    # 10 PRs: o topo são 2 PRs (SAR 1.0 e 0.9); soma total 5.5
    n, top, share, label = _concentration(sink)[("principal", "geral", "geral")]
    assert (n, top, label) == (10, 2, "exploratoria")
    assert share == pytest.approx(1.9 / 5.5)
    # python (6 PRs, soma 2.1): topo = ceil(6/5) = 2 PRs, 0.6 + 0.5
    n, top, share, _ = _concentration(sink)[("principal", "linguagem", "python")]
    assert (n, top) == (6, 2)
    assert share == pytest.approx(1.1 / 2.1)
    # por repositório, só na população principal
    assert ("principal", "repositorio", "o__b") in _concentration(sink)
    assert ("sem_bots", "repositorio", "o__b") not in _concentration(sink)


def test_descriptives_use_every_population_and_scope_and_label_the_class() -> None:
    _, sink = _run(_data())

    header, rows = sink.tables["rq1_descritivas"]
    assert header[:5] == ("populacao", "nivel", "escopo", "metrica", "n")
    assert {row[-1] for row in rows} == {"exploratoria"}
    sar_general = [r for r in rows if r[:4] == ("principal", "geral", "geral", "sar")]
    assert len(sar_general) == 1
    assert sar_general[0][4] == 10  # n
    assert sar_general[0][5] == pytest.approx(0.55)  # a média vem do cálculo do fake
    assert {row[0] for row in rows} == {
        "principal",
        "so_revisados",
        "sem_bots",
        "sem_agentes_ia",
        "sem_criacao_ou_remocao_de_modulo",
        "sem_prs_grandes",
    }


def test_sensitivity_populations_drop_the_flagged_prs() -> None:
    rows = (
        *_rows(),
        sar_row(11, "o/a", author_is_bot=True, review_activity_score=0.95),
        sar_row(12, "o/a", had_human_review=False, review_activity_score=0.05),
    )

    _, sink = _run(_data(rows))

    concentration = _concentration(sink)
    assert concentration[("principal", "geral", "geral")][0] == 12
    assert concentration[("sem_bots", "geral", "geral")][0] == 11
    assert concentration[("so_revisados", "geral", "geral")][0] == 11


def test_a_histogram_per_component_is_rendered_for_the_main_population() -> None:
    charts, _ = _run(_data())

    specs = [spec for spec, _ in charts.rendered]
    assert all(isinstance(spec, HistogramSpec) for spec in specs)
    assert [path.name for _, path in charts.rendered] == [
        f"rq1_hist_{slug}.png" for slug in ("dr", "ti", "ar", "nr", "sar")
    ]


def test_output_is_deterministic() -> None:
    _, first = _run(_data())
    _, second = _run(_data(tuple(reversed(_rows()))))

    assert first.tables == second.tables


def test_without_metric_rows_the_analysis_asks_for_compute_metrics() -> None:
    with pytest.raises(ContractViolation, match="metricas_pr_sar"):
        _run(StudyAnalysisInput((), (), ()))
