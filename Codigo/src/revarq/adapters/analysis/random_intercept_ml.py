"""Máxima verossimilhança exata do modelo com um intercepto aleatório por grupo.

O otimizador do statsmodels pode parar num ótimo local diferente conforme a plataforma. Com um
único efeito aleatório, a verossimilhança perfilada depende de um só número, ``lambda`` (a razão
entre a variância do grupo e a residual), e cada avaliação é de forma fechada. Por isso este
módulo busca ``lambda`` numa grade e refina o melhor ponto, o que dá o mesmo resultado em
qualquer máquina.
"""

from dataclasses import dataclass

import numpy
from numpy.typing import NDArray
from scipy import optimize

__all__ = ["RandomInterceptFit", "fit_random_intercept_ml"]

_Floats = NDArray[numpy.float64]
_Ints = NDArray[numpy.int64]

_LOG10_LAMBDA_GRID = numpy.linspace(-8.0, 6.0, 57)
_LOG_2_PI = float(numpy.log(2.0 * numpy.pi))


@dataclass(frozen=True, slots=True)
class RandomInterceptFit:
    """Estimativas de máxima verossimilhança; ``beta_cov`` já inclui a variância residual."""

    beta: _Floats
    beta_cov: _Floats
    group_variance: float
    residual_variance: float
    log_likelihood: float


@dataclass(frozen=True, slots=True)
class _Sums:
    """Somas por grupo que as avaliações de ``lambda`` reaproveitam."""

    xtx: _Floats
    xty: _Floats
    yty: float
    sizes: _Floats
    x_sums: _Floats
    y_sums: _Floats
    n: int


def fit_random_intercept_ml(
    y: _Floats, design: _Floats, group_codes: _Ints
) -> RandomInterceptFit | None:
    """Ajusta ``y = X b + u_g + e`` por ML; ``None`` se a matriz de efeitos fixos for singular."""
    sums = _sums(y, design, group_codes)
    best = _best_lambda(sums)
    return _fit_at(sums, best)


def _sums(y: _Floats, design: _Floats, codes: _Ints) -> _Sums:
    n_groups = int(codes.max()) + 1
    sizes = numpy.bincount(codes, minlength=n_groups).astype(float)
    x_sums = numpy.zeros((n_groups, design.shape[1]))
    y_sums = numpy.zeros(n_groups)
    numpy.add.at(x_sums, codes, design)
    numpy.add.at(y_sums, codes, y)
    return _Sums(design.T @ design, design.T @ y, float(y @ y), sizes, x_sums, y_sums, len(y))


def _weights(sums: _Sums, lam: float) -> _Floats:
    return lam / (1.0 + sums.sizes * lam)


def _gls(sums: _Sums, lam: float) -> tuple[_Floats, _Floats, float] | None:
    """``beta``, ``(X' W X)^-1`` e a soma de quadrados ponderada para um ``lambda``."""
    c = _weights(sums, lam)
    xwx = sums.xtx - (sums.x_sums * c[:, None]).T @ sums.x_sums
    xwy = sums.xty - (sums.x_sums * c[:, None]).T @ sums.y_sums
    try:
        inverse = numpy.linalg.inv(xwx)
    except numpy.linalg.LinAlgError:
        return None
    if not numpy.all(numpy.isfinite(inverse)):
        return None
    beta = inverse @ xwy
    ywy = sums.yty - float(numpy.sum(c * sums.y_sums**2))
    rss = ywy - float(beta @ xwy)
    return beta, inverse, max(rss, 0.0)


def _log_likelihood(sums: _Sums, lam: float) -> float:
    fitted = _gls(sums, lam)
    if fitted is None:
        return float("-inf")
    rss = fitted[2]
    if rss <= 0.0:
        return float("-inf")
    sigma2 = rss / sums.n
    log_det = float(numpy.sum(numpy.log1p(sums.sizes * lam)))
    return float(-0.5 * (sums.n * (_LOG_2_PI + numpy.log(sigma2) + 1.0) + log_det))


def _best_lambda(sums: _Sums) -> float:
    candidates = [0.0, *(10.0**exponent for exponent in _LOG10_LAMBDA_GRID)]
    values = [_log_likelihood(sums, lam) for lam in candidates]
    index = int(numpy.argmax(values))
    if index == 0 or index == len(candidates) - 1:
        return candidates[index]
    low, high = numpy.log10(candidates[index - 1]), numpy.log10(candidates[index + 1])
    if index == 1:
        low = _LOG10_LAMBDA_GRID[0] - 1.0
    refined = optimize.minimize_scalar(
        lambda exponent: -_log_likelihood(sums, 10.0**exponent),
        bounds=(low, high),
        method="bounded",
        options={"xatol": 1e-10},
    )
    exponent = float(refined.x)
    better = _log_likelihood(sums, 10.0**exponent)
    return 10.0**exponent if better >= values[index] else candidates[index]


def _fit_at(sums: _Sums, lam: float) -> RandomInterceptFit | None:
    fitted = _gls(sums, lam)
    if fitted is None:
        return None
    beta, inverse, rss = fitted
    sigma2 = rss / sums.n
    if sigma2 <= 0.0:
        return None
    return RandomInterceptFit(
        beta,
        sigma2 * inverse,
        lam * sigma2,
        sigma2,
        _log_likelihood(sums, lam),
    )
