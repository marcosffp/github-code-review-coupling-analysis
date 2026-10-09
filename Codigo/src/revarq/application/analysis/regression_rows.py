"""Linhas de tabela de um ajuste com erro padrão agrupado (OLS ou logística)."""

from revarq.domain.inference.regression_fit import RegressionFit
from revarq.ports.analysis_sink import Cell

__all__ = ["REGRESSION_HEADER", "regression_rows"]

REGRESSION_HEADER = (
    "modelo",
    "termo",
    "coeficiente",
    "erro_padrao_agrupado",
    "erro_padrao_classico",
    "ic95_baixo",
    "ic95_alto",
    "p",
    "n",
    "n_repos",
    "r2",
    "status",
    "descartados",
    "mensagem",
    "classe",
)


def regression_rows(
    model: str, fit: RegressionFit, label: str, only_term: str | None = None
) -> list[list[Cell]]:
    """Uma linha por termo (ou só ``only_term``); ajuste que falhou vira uma linha com o status.

    O p e o IC usam o erro padrão agrupado por repositório; o clássico vem ao lado, só como
    comparação. ``descartados`` lista as colunas constantes que o ajuste removeu.
    """
    common = [fit.n, fit.n_clusters, fit.r_squared, fit.status]
    tail = [",".join(fit.dropped) or None, fit.message or None, label]
    if not fit.ok:
        return [[model, None, None, None, None, None, None, None, *common, *tail]]
    rows = [
        [
            model,
            term.name,
            term.coefficient,
            term.std_error,
            term.classic_std_error,
            term.ci_low,
            term.ci_high,
            term.p_value,
            *common,
            *tail,
        ]
        for term in fit.terms
        if only_term is None or term.name == only_term
    ]
    if only_term is not None and not rows:  # a coluna era constante e o ajuste a descartou
        note = f"{only_term} dropped from the model"
        return [
            [model, only_term, None, None, None, None, None, None, *common, tail[0], note, label]
        ]
    return rows
