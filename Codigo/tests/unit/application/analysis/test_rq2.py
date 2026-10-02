from collections.abc import Sequence

import pytest

from revarq.application.analysis.analysis_input import AnalysisInput
from revarq.application.analysis.rq2 import analyze_rq2
from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.release_metrics_record import ReleaseMetricsRecord
from revarq.ports.chart_renderer import LinesSpec
from revarq.ports.statistical_tests import Trend
from tests.fakes.analysis_builders import release_metrics_record
from tests.fakes.contract_builders import repo
from tests.fakes.fake_analysis import FakeAnalysisSink, FakeChartRenderer, FakeStatisticalTests

_LANGUAGES = {
    repo("o/up"): Language.JAVA,
    repo("o/down"): Language.JAVA,
    repo("o/flat"): Language.JAVA,
    repo("o/py"): Language.PYTHON,
    repo("o/ts"): Language.TYPESCRIPT,
}


def _scripted_trend(values: Sequence[float | None]) -> Trend:
    """Tendência roteirizada pela primeira e pela última ASI presentes."""
    present = [value for value in values if value is not None]
    n = len(present)
    if n < 2 or present[0] == present[-1]:
        return Trend(None, None, "none", n)
    if present[-1] > present[0]:
        return Trend(0.8, 0.01, "increasing", n)
    return Trend(-0.6, 0.02, "decreasing", n)


def _series(
    name: str, asis: Sequence[float | None], skip: frozenset[int] = frozenset()
) -> list[ReleaseMetricsRecord]:
    records = []
    for position, asi in enumerate(asis):
        if position in skip:
            continue
        delta = None if position == 0 else 0.05
        records.append(release_metrics_record(position, name, asi=asi, delta_i_release=delta))
    return records


def _data(records: list[ReleaseMetricsRecord]) -> AnalysisInput:
    return AnalysisInput(_LANGUAGES, (), tuple(records), ())


def _run(
    records: list[ReleaseMetricsRecord],
) -> tuple[FakeStatisticalTests, FakeChartRenderer, FakeAnalysisSink]:
    stats = FakeStatisticalTests(trend=_scripted_trend)
    charts, sink = FakeChartRenderer(), FakeAnalysisSink()
    analyze_rq2(_data(records), stats, charts, sink)
    return stats, charts, sink


_UP = _series("o/up", [0.1, 0.2, 0.3, 0.4, 0.5, 0.6])
_DOWN = _series("o/down", [0.6, 0.5, 0.4, 0.3, 0.2, 0.1])
_FLAT = _series("o/flat", [0.5] * 6)


def test_asi_by_release_lists_every_release_ordered() -> None:
    _, _, sink = _run(_DOWN + _UP)

    header, rows = sink.tables["rq2_asi_por_release"]
    assert header == ("repo_id", "linguagem", "release", "asi", "delta_i_release")
    assert rows[0] == ("o__down", "java", "R0", 0.6, None)
    assert rows[1] == ("o__down", "java", "R1", 0.5, 0.05)
    assert [row[0] for row in rows] == ["o__down"] * 6 + ["o__up"] * 6
    assert [row[2] for row in rows[:6]] == ["R0", "R1", "R2", "R3", "R4", "R5"]


def test_trend_is_computed_over_the_six_releases_with_gaps_as_none() -> None:
    stats, _, sink = _run(_UP + _DOWN + _FLAT)

    assert stats.trend_calls == [
        [0.6, 0.5, 0.4, 0.3, 0.2, 0.1],
        [0.5] * 6,
        [0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
    ]
    header, rows = sink.tables["rq2_tendencia_por_repo"]
    assert header == ("repo_id", "linguagem", "n", "tau", "p", "tendencia")
    assert rows == [
        ("o__down", "java", 6, -0.6, 0.02, "decrescente"),
        ("o__flat", "java", 6, None, None, "sem_tendencia"),
        ("o__up", "java", 6, 0.8, 0.01, "crescente"),
    ]


def test_missing_release_and_missing_asi_become_none_in_their_position() -> None:
    no_r2 = _series("o/up", [0.1, 0.2, 0.3, 0.4, 0.5, 0.6], skip=frozenset({2}))
    no_asi_r4 = _series("o/down", [0.6, 0.5, 0.4, 0.3, None, 0.1])

    stats, _, sink = _run(no_r2 + no_asi_r4)

    assert stats.trend_calls == [
        [0.6, 0.5, 0.4, 0.3, None, 0.1],
        [0.1, 0.2, None, 0.4, 0.5, 0.6],
    ]
    _, rows = sink.tables["rq2_tendencia_por_repo"]
    assert [row[2] for row in rows] == [5, 5]
    _, release_rows = sink.tables["rq2_asi_por_release"]
    assert ("o__down", "java", "R4", None, 0.05) in release_rows


def test_language_summary_counts_directions_and_takes_the_median_tau() -> None:
    # java: crescente (0,8), decrescente (-0,6) e constante (sem tau, ignorado na mediana):
    # mediana de {0,8; -0,6} = 0,1 e 1 repositório ignorado.
    # python: um crescente -> mediana 0,8. typescript: nenhum repositório com releases.
    python = _series("o/py", [0.1, 0.2, 0.3, 0.4, 0.5, 0.6])

    _, _, sink = _run(_UP + _DOWN + _FLAT + python)

    header, rows = sink.tables["rq2_resumo_linguagem"]
    assert header == (
        "linguagem",
        "repos",
        "crescente",
        "decrescente",
        "sem_tendencia",
        "tau_mediano",
        "n_ignorados",
    )
    assert rows[0][:5] == ("java", 3, 1, 1, 1)
    assert rows[0][5] == pytest.approx(0.1, abs=1e-12)
    assert rows[0][6] == 1
    assert rows[1] == ("python", 1, 1, 0, 0, 0.8, 0)
    assert rows[2] == ("typescript", 0, 0, 0, 0, None, 0)


def test_chart_has_one_series_per_repository_over_r0_to_r5() -> None:
    _, charts, _ = _run(_UP + _FLAT)

    ((spec, target),) = charts.rendered
    assert str(target) == "/fake/rq2_asi_linhas.png"
    assert isinstance(spec, LinesSpec)
    assert [series.label for series in spec.series] == ["o__flat", "o__up"]
    assert spec.series[1].x == (0.0, 1.0, 2.0, 3.0, 4.0, 5.0)
    assert spec.series[1].y == (0.1, 0.2, 0.3, 0.4, 0.5, 0.6)


def test_without_releases_every_table_is_empty_and_the_chart_is_still_rendered() -> None:
    _, charts, sink = _run([])

    assert sink.tables["rq2_asi_por_release"][1] == []
    assert sink.tables["rq2_tendencia_por_repo"][1] == []
    assert len(sink.tables["rq2_resumo_linguagem"][1]) == 3
    assert len(charts.rendered) == 1


def test_release_beyond_r5_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation):
        _run([release_metrics_record(6, "o/up")])
