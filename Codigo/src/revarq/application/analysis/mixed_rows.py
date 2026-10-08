"""Linhas de tabela dos modelos do RQ4: o misto e o OLS com erro padrão agrupado."""

from revarq.domain.inference.mixed_fit import MixedFit
from revarq.domain.inference.regression_fit import RegressionFit
from revarq.ports.analysis_sink import Cell

__all__ = ["MODEL_HEADER", "mixed_rows", "ols_rows"]

MODEL_HEADER = (
    "modelo",
    "termo",
    "coeficiente",
    "erro_padrao",
    "erro_padrao_classico",
    "ic95_baixo",
    "ic95_alto",
    "p",
    "n",
    "n_repos",
    "n_modulos",
    "variancia_repo",
    "variancia_modulo",
    "variancia_residual",
    "status",
    "mensagem",
    "classe",
)
_EMPTY_STATS: list[Cell] = [None] * 6


def mixed_rows(
    model: str, fit: MixedFit, label: str, only_term: str | None = None
) -> list[list[Cell]]:
    """Uma linha por efeito fixo (ou só ``only_term``); falha vira uma linha com o ``status``.

    ``erro_padrao`` e o IC são de Wald; ``singular`` mantém as estimativas e marca o status.
    """
    tail: list[Cell] = [
        fit.n,
        fit.n_groups,
        fit.n_nested_groups,
        fit.group_variance,
        fit.nested_variance,
        fit.residual_variance,
        fit.status,
        fit.message or None,
        label,
    ]
    rows: list[list[Cell]] = [
        [
            model,
            effect.name,
            effect.coefficient,
            effect.std_error,
            None,
            effect.ci_low,
            effect.ci_high,
            effect.p_value,
            *tail,
        ]
        for effect in fit.terms
        if only_term is None or effect.name == only_term
    ]
    if not rows:
        return [[model, only_term, *_EMPTY_STATS, *tail]]
    return rows


def ols_rows(
    model: str, fit: RegressionFit, label: str, only_term: str | None = None
) -> list[list[Cell]]:
    """O OLS agrupado por repositório no mesmo formato; o clássico vem na coluna ao lado."""
    tail: list[Cell] = [
        fit.n,
        fit.n_clusters,
        None,
        None,
        None,
        None,
        fit.status,
        fit.message or None,
        label,
    ]
    rows: list[list[Cell]] = [
        [
            model,
            term.name,
            term.coefficient,
            term.std_error,
            term.classic_std_error,
            term.ci_low,
            term.ci_high,
            term.p_value,
            *tail,
        ]
        for term in fit.terms
        if only_term is None or term.name == only_term
    ]
    if not rows:
        return [[model, only_term, *_EMPTY_STATS, *tail]]
    return rows
