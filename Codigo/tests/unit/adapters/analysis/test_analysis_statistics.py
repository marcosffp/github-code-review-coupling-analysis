import pytest

from revarq.adapters.analysis.analysis_statistics import AnalysisStatistics
from revarq.ports.statistical_tests import StatisticalTests


def test_it_satisfies_the_port() -> None:
    statistics: StatisticalTests = AnalysisStatistics()

    assert statistics.descriptives([1.0, 2.0, 3.0]).median == 2.0


def test_every_method_is_delegated_to_the_matching_adapter() -> None:
    statistics = AnalysisStatistics()

    assert statistics.spearman([1, 2, 3, 4], [1, 2, 3, 4]).rho == pytest.approx(1.0)
    assert statistics.trend([1, 2, 3, 4, 5, 6]).direction == "increasing"
    regression = statistics.ols([5, 8, 11, 14], {"x": [1, 2, 3, 4]})
    assert regression.terms[1].coefficient == pytest.approx(3.0)
