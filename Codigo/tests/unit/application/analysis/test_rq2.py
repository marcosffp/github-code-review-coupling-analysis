import numpy
import pytest

from revarq.adapters.analysis.analysis_statistics import AnalysisStatistics
from revarq.application.analysis.rq2 import analyze_rq2
from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.module_window_sar_record import ModuleWindowSarRecord
from revarq.domain.models.study_analysis_input import StudyAnalysisInput
from revarq.ports.chart_renderer import LinesSpec
from tests.fakes.fake_analysis import FakeAnalysisSink, FakeChartRenderer
from tests.fakes.sar_builders import module_window_sar_row

_WINDOWS = range(1, 13)


def _units(repo: str, language: Language, edges: list[int]) -> list[ModuleWindowSarRecord]:
    """Dois módulos por repositório, cada um com ``b`` = arestas: metade da soma é ``edges``."""
    return [
        module_window_sar_row(module, window, repo, language=language, boundary=count)
        for window, count in zip(_WINDOWS, edges, strict=True)
        for module in ("a", "b")
    ]


def _data() -> StudyAnalysisInput:
    rng = numpy.random.default_rng(7)
    units: list[ModuleWindowSarRecord] = []
    for index in range(6):  # python: crescimento linear
        edges = [int(10 + 3 * index + 2 * w + rng.integers(-1, 2)) for w in _WINDOWS]
        units += _units(f"o/py{index}", Language.PYTHON, edges)
    for index in range(6):  # typescript: crescimento quadrático
        edges = [int(5 + index + 0.4 * (w - 6) ** 2 * 3 + rng.integers(-1, 2)) for w in _WINDOWS]
        units += _units(f"o/ts{index}", Language.TYPESCRIPT, edges)
    return StudyAnalysisInput((), (), tuple(units))


def _run(data: StudyAnalysisInput) -> tuple[FakeChartRenderer, FakeAnalysisSink]:
    charts, sink = FakeChartRenderer(), FakeAnalysisSink()
    analyze_rq2(data, AnalysisStatistics(), charts, sink)
    return charts, sink


def test_edges_between_modules_are_half_the_summed_boundary() -> None:
    _, sink = _run(_data())

    header, rows = sink.tables["rq2_arestas_por_janela"]
    assert header == ("repo_id", "linguagem", "janela", "arestas_entre", "n_modulos", "classe")
    first = rows[0]
    assert first[:3] == ("o__py0", "python", 1)
    assert first[4] == 2
    assert first[-1] == "exploratoria"
    assert len(rows) == 12 * 12


def test_the_mixed_model_prefers_the_functional_form_of_each_language() -> None:
    _, sink = _run(_data())

    _, rows = sink.tables["rq2_comparacao"]
    by_language = {row[0]: row for row in rows}
    py, ts = by_language["python"], by_language["typescript"]
    assert py[3:6] == ("linear", "linear", "linear")
    assert ts[3:6] == ("quadratic", "quadratic", "quadratic")
    assert ts[2] == pytest.approx(0.0, abs=1e-6)
    assert float(py[2] or 0) > 0.05


def test_the_linear_slope_is_recovered_within_tolerance() -> None:
    _, sink = _run(_data())

    _, rows = sink.tables["rq2_modelos"]
    linear_python = next(r for r in rows if r[0] == "python" and r[1] == "linear")
    assert linear_python[2] == "ok"
    assert linear_python[9] == pytest.approx(2.0, abs=0.1)  # coef_t
    assert linear_python[3:5] == (72, 6)  # n, n_repos
    assert linear_python[-1] == "exploratoria"


def test_mann_kendall_by_repository_and_the_language_summary() -> None:
    _, sink = _run(_data())

    _, trends = sink.tables["rq2_tendencia_por_repo"]
    assert len(trends) == 12
    assert {row[5] for row in trends if row[1] == "python"} == {"crescente"}
    _, summary = sink.tables["rq2_resumo_linguagem"]
    python = next(row for row in summary if row[0] == "python")
    assert python[1:5] == (6, 6, 0, 0)


def test_the_chart_has_a_line_per_repository() -> None:
    charts, _ = _run(_data())

    spec, path = charts.rendered[0]
    assert isinstance(spec, LinesSpec)
    assert len(spec.series) == 12
    assert path.name == "rq2_arestas_linhas.png"


def test_a_single_repository_is_reported_by_status_not_by_exception() -> None:
    units = _units("o/only", Language.PYTHON, list(range(10, 22)))

    _, sink = _run(StudyAnalysisInput((), (), tuple(units)))

    _, rows = sink.tables["rq2_modelos"]
    assert {row[2] for row in rows} == {"single_group"}


def test_output_does_not_depend_on_the_input_order() -> None:
    data = _data()
    shuffled = StudyAnalysisInput((), (), tuple(reversed(data.module_windows)))

    _, first = _run(data)
    _, second = _run(shuffled)

    assert first.tables == second.tables


def test_without_module_windows_the_analysis_asks_for_compute_metrics() -> None:
    with pytest.raises(ContractViolation, match="metricas_modulo_janela"):
        _run(StudyAnalysisInput((), (), ()))
