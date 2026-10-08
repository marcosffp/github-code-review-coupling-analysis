"""Composição dos adapters de estatística atrás da porta ``StatisticalTests``."""

from collections.abc import Mapping, Sequence

from revarq.adapters.analysis.scipy_statistics import ScipyStatistics
from revarq.adapters.analysis.statsmodels_clustered import StatsmodelsClusteredRegression
from revarq.adapters.analysis.statsmodels_mixed import StatsmodelsMixedModels
from revarq.adapters.analysis.statsmodels_regression import StatsmodelsRegression
from revarq.domain.inference.mixed_fit import MixedFit, TrendComparison
from revarq.domain.inference.regression_fit import RegressionFit
from revarq.ports.statistical_tests import Correlation, Descriptives, Regression, Trend

__all__ = ["AnalysisStatistics"]


class AnalysisStatistics:
    """Delega descritivas, Spearman e tendência ao scipy e as regressões ao statsmodels."""

    def __init__(
        self,
        scipy_statistics: ScipyStatistics | None = None,
        regression: StatsmodelsRegression | None = None,
        clustered: StatsmodelsClusteredRegression | None = None,
        mixed: StatsmodelsMixedModels | None = None,
    ) -> None:
        self._scipy = scipy_statistics or ScipyStatistics()
        self._regression = regression or StatsmodelsRegression()
        self._clustered = clustered or StatsmodelsClusteredRegression()
        self._mixed = mixed or StatsmodelsMixedModels()

    def descriptives(self, values: Sequence[float]) -> Descriptives:
        return self._scipy.descriptives(values)

    def spearman(self, x: Sequence[float], y: Sequence[float]) -> Correlation:
        return self._scipy.spearman(x, y)

    def trend(self, values: Sequence[float | None]) -> Trend:
        return self._scipy.trend(values)

    def ols(
        self, y: Sequence[float], predictors: Mapping[str, Sequence[float | str]]
    ) -> Regression:
        return self._regression.ols(y, predictors)

    def fit_ols(
        self,
        y: Sequence[float],
        predictors: Mapping[str, Sequence[float | str]],
        clusters: Sequence[str],
    ) -> RegressionFit:
        return self._clustered.fit_ols(y, predictors, clusters)

    def fit_logit(
        self,
        y: Sequence[float],
        predictors: Mapping[str, Sequence[float | str]],
        clusters: Sequence[str],
    ) -> RegressionFit:
        return self._clustered.fit_logit(y, predictors, clusters)

    def fit_mixed(
        self,
        y: Sequence[float],
        predictors: Mapping[str, Sequence[float | str]],
        groups: Sequence[str],
        nested_groups: Sequence[str] | None = None,
    ) -> MixedFit:
        return self._mixed.fit_mixed(y, predictors, groups, nested_groups)

    def compare_trend_models(
        self, y: Sequence[float], t: Sequence[float], groups: Sequence[str]
    ) -> TrendComparison:
        return self._mixed.compare_trend_models(y, t, groups)

    def trend_by_group(
        self, y: Sequence[float | None], t: Sequence[float], groups: Sequence[str]
    ) -> Mapping[str, Trend]:
        return self._mixed.trend_by_group(y, t, groups)
