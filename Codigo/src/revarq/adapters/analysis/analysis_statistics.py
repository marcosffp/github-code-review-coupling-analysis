"""Composição dos adapters de estatística atrás da porta ``StatisticalTests``."""

from collections.abc import Callable, Mapping, Sequence

from revarq.adapters.analysis.cluster_bootstrap import NumpyClusterBootstrap
from revarq.adapters.analysis.power_analysis import PowerAnalysis
from revarq.adapters.analysis.scipy_statistics import ScipyStatistics
from revarq.adapters.analysis.statsmodels_clustered import StatsmodelsClusteredRegression
from revarq.adapters.analysis.statsmodels_mixed import StatsmodelsMixedModels
from revarq.adapters.analysis.statsmodels_regression import StatsmodelsRegression
from revarq.domain.inference.mixed_fit import MixedFit, TrendComparison
from revarq.domain.inference.regression_fit import RegressionFit
from revarq.domain.inference.resampling import BootstrapSummary, Reliability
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
        self._bootstrap = NumpyClusterBootstrap()
        self._power = PowerAnalysis()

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

    def wild_cluster_score_pvalue(  # noqa: PLR0913, PLR0917 - o ajuste e a semente do sorteio
        self,
        y: Sequence[float],
        predictors: Mapping[str, Sequence[float | str]],
        clusters: Sequence[str],
        term: str,
        replicates: int,
        seed: int,
    ) -> float | None:
        return self._clustered.wild_cluster_score_pvalue(
            y, predictors, clusters, term, replicates, seed
        )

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

    def bootstrap_clusters[Row](
        self,
        data: Mapping[str, Sequence[Row]],
        statistic: Callable[[Sequence[Row]], float | None],
        n: int = 2000,
        seed: int = 42,
    ) -> BootstrapSummary:
        return self._bootstrap.bootstrap_clusters(data, statistic, n, seed)

    def minimum_detectable_rho(
        self, n_effective: float, power: float, alpha: float = 0.05
    ) -> float | None:
        return self._power.minimum_detectable_rho(n_effective, power, alpha)

    def kish_effective_n(self, cluster_sizes: Sequence[int]) -> float:
        return self._power.kish_effective_n(cluster_sizes)

    def conservative_effective_n(self, cluster_sizes: Sequence[int]) -> int:
        return self._power.conservative_effective_n(cluster_sizes)

    def split_half_reliability(
        self,
        units: Sequence[Sequence[float]],
        groups: Sequence[str],
        seed: int = 42,
        n_splits: int = 100,
    ) -> Reliability:
        return self._power.split_half_reliability(units, groups, seed, n_splits)

    def attenuation_corrected(self, rho: float, reliability: float) -> float | None:
        return self._power.attenuation_corrected(rho, reliability)

    def ci_excludes(self, ci_low: float, ci_high: float, rho_threshold: float) -> bool:
        return self._power.ci_excludes(ci_low, ci_high, rho_threshold)
