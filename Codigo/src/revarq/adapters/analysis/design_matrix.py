"""Matriz de desenho compartilhada pelas regressões: constante, dummies e colunas validadas."""

from collections.abc import Mapping, Sequence

import numpy
import pandas

from revarq.adapters.analysis.numeric_inputs import require_finite_values
from revarq.domain.errors import ContractViolation

__all__ = [
    "INTERCEPT",
    "Column",
    "design_matrix",
    "split_constant",
    "validated_columns",
]

INTERCEPT = "intercept"

Column = Sequence[float | str]


def validated_columns(predictors: Mapping[str, Column], n: int) -> dict[str, Column]:
    """Confere tamanho, homogeneidade e finitude de cada coluna preditora."""
    for name, column in predictors.items():
        if len(column) != n:
            raise ContractViolation(f"predictor {name!r} has {len(column)} values, expected {n}")
        _require_homogeneous(name, column)
    return dict(predictors)


def split_constant(columns: Mapping[str, Column]) -> tuple[dict[str, Column], tuple[str, ...]]:
    """Separa as colunas com variação das constantes (estas vão para ``dropped``)."""
    kept = {name: column for name, column in columns.items() if len(set(column)) > 1}
    dropped = tuple(name for name in columns if name not in kept)
    return kept, dropped


def design_matrix(columns: Mapping[str, Column]) -> pandas.DataFrame:
    """Constante seguida das colunas; texto vira dummies com a primeira categoria de referência."""
    design = pandas.concat([_expand(name, column) for name, column in columns.items()], axis=1)
    design.insert(0, INTERCEPT, 1.0)
    return design


def _require_homogeneous(name: str, column: Column) -> None:
    if _is_text(column):
        return
    if any(isinstance(value, str) for value in column):
        raise ContractViolation(f"predictor {name!r} mixes numbers and text")
    require_finite_values([value for value in column if not isinstance(value, str)], name)


def _is_text(column: Column) -> bool:
    return len(column) > 0 and all(isinstance(value, str) for value in column)


def _expand(name: str, column: Column) -> pandas.DataFrame:
    if _is_text(column):
        return pandas.get_dummies(
            pandas.Series(list(column), dtype=object), prefix=name, drop_first=True, dtype=float
        )
    return pandas.DataFrame({name: numpy.asarray(column, dtype=float)})
