"""Porta dos testes estatísticos, sem acoplamento a uma biblioteca."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_non_negative

__all__ = [
    "Correlation",
    "Descriptives",
    "Regression",
    "RegressionTerm",
    "StatisticalTests",
    "Trend",
    "TrendDirection",
    "UnestimableRegression",
]

TrendDirection = Literal["increasing", "decreasing", "none"]


@dataclass(frozen=True, slots=True)
class Descriptives:
    """Estatísticas descritivas; vazias quando não há dados suficientes."""

    n: int
    mean: float | None
    std: float | None
    minimum: float | None
    q1: float | None
    median: float | None
    q3: float | None
    maximum: float | None
    skewness: float | None

    def __post_init__(self) -> None:
        require_non_negative(self.n, "n")


@dataclass(frozen=True, slots=True)
class Correlation:
    rho: float | None
    p_value: float | None
    n: int

    def __post_init__(self) -> None:
        require_non_negative(self.n, "n")


@dataclass(frozen=True, slots=True)
class Trend:
    tau: float | None
    p_value: float | None
    direction: TrendDirection
    n: int

    def __post_init__(self) -> None:
        require_non_negative(self.n, "n")


@dataclass(frozen=True, slots=True)
class RegressionTerm:
    name: str
    coefficient: float
    std_error: float
    p_value: float


@dataclass(frozen=True, slots=True)
class Regression:
    terms: tuple[RegressionTerm, ...]
    r_squared: float | None
    n: int
    dropped: tuple[str, ...]

    def __post_init__(self) -> None:
        require_non_negative(self.n, "n")


class UnestimableRegression(ContractViolation):
    """Os dados não permitem estimar a regressão (resposta constante, colinearidade etc.).

    É uma limitação dos dados, não do contrato: o chamador pode registrar o motivo e seguir.
    """


class StatisticalTests(Protocol):
    def descriptives(self, values: Sequence[float]) -> Descriptives:
        """Estatísticas descritivas; ``std`` exige n >= 2 e ``skewness`` exige n >= 3."""
        ...

    def spearman(self, x: Sequence[float], y: Sequence[float]) -> Correlation:
        """Correlação de Spearman bicaudal entre duas séries pareadas."""
        ...

    def trend(self, values: Sequence[float | None]) -> Trend:
        """Tendência monotônica; a posição é o tempo e ``None`` é ignorado mantendo a posição."""
        ...

    def ols(
        self, y: Sequence[float], predictors: Mapping[str, Sequence[float | str]]
    ) -> Regression:
        """Regressão linear por mínimos quadrados; colunas ``str`` viram dummies.

        Levanta ``UnestimableRegression`` quando os dados não permitem estimar o modelo.
        """
        ...
