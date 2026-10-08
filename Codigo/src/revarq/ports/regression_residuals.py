"""Porta do resíduo de uma regressão linear com efeitos fixos categóricos."""

from collections.abc import Sequence
from typing import Protocol

__all__ = ["RegressionResiduals"]


class RegressionResiduals(Protocol):
    """Função pura: resposta e matrizes de explicativas viram resíduos."""

    def residuals(
        self,
        response: Sequence[float],
        numeric: Sequence[Sequence[float]],
        categorical: Sequence[Sequence[str]],
    ) -> list[float]:
        """Resíduos do OLS de ``response`` sobre uma constante, as colunas ``numeric`` e as
        colunas ``categorical`` (uma dummy por categoria, menos a de referência).

        Todas as colunas têm o tamanho de ``response``. A ordem dos resíduos é a da entrada.
        Colunas constantes e colinearidade não são erro: o resíduo é a projeção ortogonal.
        """
        ...
