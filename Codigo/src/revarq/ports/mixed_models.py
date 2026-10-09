"""Porta dos modelos mistos e da tendência por repositório."""

from collections.abc import Mapping, Sequence
from typing import Protocol

from revarq.domain.inference.mixed_fit import MixedFit, TrendComparison
from revarq.ports.statistical_tests import Trend

__all__ = ["MixedModels"]


class MixedModels(Protocol):
    def fit_mixed(
        self,
        y: Sequence[float],
        predictors: Mapping[str, Sequence[float | str]],
        groups: Sequence[str],
        nested_groups: Sequence[str] | None = None,
    ) -> MixedFit:
        """Modelo misto com intercepto aleatório por grupo (REML).

        ``nested_groups`` (por exemplo o módulo) adiciona um intercepto aleatório aninhado ao
        grupo (o repositório); o mesmo rótulo em grupos diferentes é tratado como unidades
        distintas. Não convergência, singularidade e grupo único voltam em ``status``.
        """
        ...

    def compare_trend_models(
        self, y: Sequence[float], t: Sequence[float], groups: Sequence[str]
    ) -> TrendComparison:
        """Tendência linear contra quadrática, com razão de verossimilhança (ML), AIC e BIC."""
        ...

    def trend_by_group(
        self, y: Sequence[float | None], t: Sequence[float], groups: Sequence[str]
    ) -> Mapping[str, Trend]:
        """Mann-Kendall de cada grupo, com a série ordenada por ``t``; ``None`` é ignorado."""
        ...
