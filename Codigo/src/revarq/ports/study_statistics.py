"""Porta única das estatísticas das análises do protocolo (RQ1 a RQ4)."""

from typing import Protocol

from revarq.ports.cluster_resampling import ClusterBootstrap, StatisticalPower
from revarq.ports.clustered_regression import ClusteredRegression
from revarq.ports.mixed_models import MixedModels
from revarq.ports.statistical_tests import StatisticalTests

__all__ = ["StudyStatistics"]


class StudyStatistics(
    StatisticalTests, ClusteredRegression, MixedModels, ClusterBootstrap, StatisticalPower, Protocol
):
    """Descritivas, regressão agrupada, modelos mistos, bootstrap de repositórios e poder."""
