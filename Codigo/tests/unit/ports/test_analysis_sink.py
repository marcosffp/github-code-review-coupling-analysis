from pathlib import Path

import pytest

from revarq.domain.errors import ContractViolation
from revarq.ports.analysis_sink import AnalysisSink, require_slug
from revarq.ports.chart_renderer import HistogramSpec
from revarq.ports.statistical_tests import Correlation, StatisticalTests
from tests.fakes.fake_analysis import FakeAnalysisSink, FakeChartRenderer, FakeStatisticalTests


@pytest.mark.parametrize("name", ["rq1_descritivas", "a", "x9_y"])
def test_valid_slug_is_accepted(name: str) -> None:
    require_slug(name)


@pytest.mark.parametrize("name", ["", "Rq1", "rq 1", "rq1.csv", "../x", "rq1-a", "ação"])
def test_invalid_slug_is_rejected(name: str) -> None:
    with pytest.raises(ContractViolation):
        require_slug(name)


def test_fake_sink_keeps_tables_in_memory_and_builds_chart_paths() -> None:
    fake = FakeAnalysisSink()
    sink: AnalysisSink = fake

    sink.table("rq1_x", ["a", "b"], iter([(1, None), (2.5, "z")]))

    assert fake.tables["rq1_x"] == (("a", "b"), [(1, None), (2.5, "z")])
    assert sink.chart_path("rq1_h") == Path("/fake/rq1_h.png")


def test_fake_sink_validates_slugs() -> None:
    sink = FakeAnalysisSink()

    with pytest.raises(ContractViolation):
        sink.table("Bad Name", [], [])
    with pytest.raises(ContractViolation):
        sink.chart_path("Bad Name")


def test_fake_renderer_records_calls() -> None:
    renderer = FakeChartRenderer()
    spec = HistogramSpec("t", "x", (1.0,))

    renderer.render(spec, Path("/a.png"))

    assert renderer.rendered == [(spec, Path("/a.png"))]


def test_fake_statistics_default_and_scripted_results() -> None:
    default: StatisticalTests = FakeStatisticalTests()
    assert default.descriptives([1.0, 3.0]).mean == 2.0
    assert default.descriptives([]).n == 0
    assert default.spearman([1.0], [2.0]) == Correlation(None, None, 1)
    assert default.trend([1.0, None]).n == 1
    assert default.ols([1.0, 2.0], {"a": [1.0, 2.0]}).n == 2

    scripted = FakeStatisticalTests(spearman=lambda x, y: Correlation(0.5, 0.1, len(x)))
    assert scripted.spearman([1.0, 2.0], [2.0, 3.0]).rho == 0.5
    assert scripted.spearman_calls == [([1.0, 2.0], [2.0, 3.0])]
