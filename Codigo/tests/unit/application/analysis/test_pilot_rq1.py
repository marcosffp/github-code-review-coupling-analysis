from collections.abc import Sequence

import pytest

from revarq.application.analysis.pilot_rq1 import analyze_pilot_rq1
from revarq.domain.errors import ContractViolation
from revarq.domain.models.analysis_input import AnalysisInput
from revarq.domain.models.language import Language
from revarq.ports.chart_renderer import HistogramSpec
from revarq.ports.statistical_tests import Descriptives
from tests.fakes.analysis_builders import pr_metrics
from tests.fakes.contract_builders import pull_request_record, repo
from tests.fakes.fake_analysis import FakeAnalysisSink, FakeChartRenderer, FakeStatisticalTests

_LANGUAGES = {
    repo("o/j"): Language.PYTHON,
    repo("o/p"): Language.TYPESCRIPT,
}
_METRIC_SLUGS = ("dr", "ti", "ar", "sar", "n_revisores")


def _stats() -> FakeStatisticalTests:
    def descriptives(values: Sequence[float]) -> Descriptives:
        if not values:
            return Descriptives(0, None, None, None, None, None, None, None, None)
        total = sum(values)
        return Descriptives(len(values), total, 1.0, min(values), 2.0, 3.0, 4.0, max(values), 5.0)

    return FakeStatisticalTests(descriptives=descriptives)


def _data(
    sars: dict[tuple[str, int], float], reviewers: dict[tuple[str, int], int]
) -> AnalysisInput:
    return AnalysisInput(
        language_of=_LANGUAGES,
        pr_metrics=tuple(
            pr_metrics(pr_id, name, sar=sar, review_density=sar * 2, iteration_rate=sar * 3)
            for (name, pr_id), sar in sars.items()
        ),
        release_metrics=(),
        pull_requests=tuple(
            pull_request_record(pr_id, name, reviewer_count=reviewers[(name, pr_id)])
            for (name, pr_id) in sars
        ),
    )


_SARS = {("o/j", 1): 0.5, ("o/j", 2): 0.25, ("o/p", 1): 0.125}
_REVIEWERS = {("o/j", 1): 1, ("o/j", 2): 3, ("o/p", 1): 2}


def _run(data: AnalysisInput) -> tuple[FakeStatisticalTests, FakeChartRenderer, FakeAnalysisSink]:
    stats, charts, sink = _stats(), FakeChartRenderer(), FakeAnalysisSink()
    analyze_pilot_rq1(data, stats, charts, sink)
    return stats, charts, sink


def test_descriptive_table_has_a_row_per_scope_and_metric_in_a_fixed_order() -> None:
    _, _, sink = _run(_data(_SARS, _REVIEWERS))

    header, rows = sink.tables["rq1_descritivas"]
    assert header == (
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
    assert [(row[0], row[1]) for row in rows] == [
        (scope, metric) for scope in ("geral", "python", "typescript") for metric in _METRIC_SLUGS
    ]


def test_descriptives_receive_the_values_of_each_scope() -> None:
    stats, _, sink = _run(_data(_SARS, _REVIEWERS))

    # ordem das chamadas: geral (dr, ti, ar, sar, n_revisores), python (j), typescript (p).
    # PRs ordenados por (repo, pr): j1, j2, p1; dr = 2*sar, ti = 3*sar, ar = 0,5 (padrão).
    assert stats.descriptives_calls[:5] == [
        [1.0, 0.5, 0.25],
        [1.5, 0.75, 0.375],
        [0.5, 0.5, 0.5],
        [0.5, 0.25, 0.125],
        [1.0, 3.0, 2.0],
    ]
    assert stats.descriptives_calls[10:] == [[0.25], [0.375], [0.5], [0.125], [2.0]]
    _, rows = sink.tables["rq1_descritivas"]
    python_sar = next(row for row in rows if row[:2] == ("python", "sar"))
    assert python_sar == ("python", "sar", 2, 0.75, 1.0, 0.25, 2.0, 3.0, 4.0, 0.5, 5.0)


def test_scope_without_pull_requests_has_n_zero_and_empty_cells() -> None:
    only_python = {key: sar for key, sar in _SARS.items() if key[0] == "o/j"}
    _, _, sink = _run(_data(only_python, _REVIEWERS))

    _, rows = sink.tables["rq1_descritivas"]
    typescript = [row for row in rows if row[0] == "typescript"]
    assert len(typescript) == 5
    assert all(row[2:] == (0, *([None] * 8)) for row in typescript)


def test_concentration_of_ten_pull_requests_is_computed_by_hand() -> None:
    # SAR dos 10 PRs: 0,5; 0,3 e oito de 0,05 -> soma 1,2. Top 20% = ceil(10/5) = 2 PRs
    # (0,5 + 0,3 = 0,8) -> fração 0,8 / 1,2 = 2/3.
    sars = {("o/j", 1): 0.5, ("o/j", 2): 0.3} | {("o/j", 10 + i): 0.05 for i in range(8)}
    reviewers = dict.fromkeys(sars, 1)

    _, _, sink = _run(_data(sars, reviewers))

    header, rows = sink.tables["rq1_concentracao"]
    assert header == ("escopo", "n_prs", "prs_top20", "fracao_sar_top20")
    general = rows[0]
    assert general[:3] == ("geral", 10, 2)
    assert general[3] == pytest.approx(2 / 3, abs=1e-12)


def test_top_group_rounds_up() -> None:
    # 3 PRs -> ceil(3/5) = 1 PR no topo: 0,5 / 0,875 = 4/7.
    _, _, sink = _run(_data(_SARS, _REVIEWERS))

    _, rows = sink.tables["rq1_concentracao"]
    assert rows[0][:3] == ("geral", 3, 1)
    assert rows[0][3] == pytest.approx(4 / 7, abs=1e-12)
    assert rows[1][:3] == ("python", 2, 1)
    assert rows[1][3] == pytest.approx(0.5 / 0.75, abs=1e-12)


def test_concentration_of_empty_scope_has_no_fraction() -> None:
    only_python = {key: sar for key, sar in _SARS.items() if key[0] == "o/j"}
    _, _, sink = _run(_data(only_python, _REVIEWERS))

    _, rows = sink.tables["rq1_concentracao"]
    assert rows[2] == ("typescript", 0, 0, None)


def test_concentration_of_all_zero_sar_has_no_fraction() -> None:
    _, _, sink = _run(_data({("o/j", 1): 0.0, ("o/j", 2): 0.0}, {("o/j", 1): 1, ("o/j", 2): 1}))

    _, rows = sink.tables["rq1_concentracao"]
    assert rows[0] == ("geral", 2, 1, None)


def test_one_histogram_per_metric_in_the_general_scope() -> None:
    _, charts, _ = _run(_data(_SARS, _REVIEWERS))

    targets = [str(target) for _, target in charts.rendered]
    assert targets == [f"/fake/rq1_hist_{metric}.png" for metric in _METRIC_SLUGS]
    sar_spec = charts.rendered[3][0]
    assert isinstance(sar_spec, HistogramSpec)
    assert sar_spec.values == (0.5, 0.25, 0.125)
    reviewers_spec = charts.rendered[4][0]
    assert isinstance(reviewers_spec, HistogramSpec)
    assert reviewers_spec.values == (1.0, 3.0, 2.0)


def test_metric_without_pull_request_is_a_contract_violation() -> None:
    data = _data(_SARS, _REVIEWERS)
    missing_pr = AnalysisInput(
        data.language_of, data.pr_metrics, data.release_metrics, data.pull_requests[:-1]
    )

    with pytest.raises(ContractViolation):
        _run(missing_pr)


def test_pull_request_without_metric_is_a_contract_violation() -> None:
    data = _data(_SARS, _REVIEWERS)
    missing_metric = AnalysisInput(
        data.language_of, data.pr_metrics[:-1], data.release_metrics, data.pull_requests
    )

    with pytest.raises(ContractViolation):
        _run(missing_metric)


def test_pull_requests_without_production_files_have_no_metric_and_are_not_paired() -> None:
    data = _data(_SARS, _REVIEWERS)
    without_metric = pull_request_record(
        99, "o/j", production_files=0, discussed_files=0, reviewer_count=0
    )
    with_extra = AnalysisInput(
        data.language_of,
        data.pr_metrics,
        data.release_metrics,
        (*data.pull_requests, without_metric),
    )

    _, _, sink = _run(with_extra)

    assert sink.tables["rq1_descritivas"][1][0][2] == 3
