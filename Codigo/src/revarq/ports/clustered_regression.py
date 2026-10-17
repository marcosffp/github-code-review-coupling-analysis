"""Porta das regressões com erro padrão agrupado por repositório."""

from collections.abc import Mapping, Sequence
from typing import Protocol

from revarq.domain.inference.regression_fit import RegressionFit

__all__ = ["ClusteredRegression"]


class ClusteredRegression(Protocol):
    def fit_ols(
        self,
        y: Sequence[float],
        predictors: Mapping[str, Sequence[float | str]],
        clusters: Sequence[str],
    ) -> RegressionFit:
        """OLS com constante; colunas ``str`` viram dummies e colunas constantes são descartadas.

        O erro padrão agrupado usa a correção de poucos clusters ``G/(G-1) * (N-1)/(N-k)``;
        p e IC usam t com ``G-1`` graus de liberdade. Falhas estatísticas (cluster único,
        colinearidade, poucos dados) voltam em ``status``; entradas malformadas levantam
        ``ContractViolation``.
        """
        ...

    def fit_logit(
        self,
        y: Sequence[float],
        predictors: Mapping[str, Sequence[float | str]],
        clusters: Sequence[str],
    ) -> RegressionFit:
        """Regressão logística (``y`` em 0/1) com a mesma covariância agrupada do OLS.

        Não convergência e separação perfeita voltam em ``status``, sem exceção.
        """
        ...

    def wild_cluster_score_pvalue(  # noqa: PLR0913, PLR0917 - o ajuste e a semente do sorteio
        self,
        y: Sequence[float],
        predictors: Mapping[str, Sequence[float | str]],
        clusters: Sequence[str],
        term: str,
        replicates: int,
        seed: int,
    ) -> float | None:
        """p do ``term`` da logística pelo *wild cluster bootstrap* de escore, ou ``None``.

        Para poucos repositórios (menos de 50), onde o erro padrão agrupado é otimista.
        """
        ...
