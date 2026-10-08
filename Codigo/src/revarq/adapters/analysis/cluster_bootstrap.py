"""Bootstrap de repositórios inteiros com numpy, determinístico dada a semente."""

import math
from collections.abc import Callable, Mapping, Sequence

import numpy

from revarq.domain.errors import ContractViolation
from revarq.domain.inference.resampling import BootstrapStatus, BootstrapSummary

__all__ = ["NumpyClusterBootstrap"]

_MIN_CLUSTERS = 2
_LOWER_PERCENTILE = 2.5
_UPPER_PERCENTILE = 97.5
_MIN_VALID_SHARE = 0.5


class NumpyClusterBootstrap:
    """Implementa ``ClusterBootstrap``: percentis 2,5/97,5 e desvio (ddof=1) das réplicas.

    Os repositórios entram na ordem de ``data``; cada réplica sorteia ``G`` índices com
    reposição de um ``numpy.random.default_rng(seed)``. Menos da metade de réplicas válidas
    marca o resumo como ``unstable``.
    """

    def bootstrap_clusters[Row](
        self,
        data: Mapping[str, Sequence[Row]],
        statistic: Callable[[Sequence[Row]], float | None],
        n: int = 2000,
        seed: int = 42,
    ) -> BootstrapSummary:
        if n < 1:
            raise ContractViolation(f"n must be at least 1, got {n}")
        clusters = list(data.values())
        if len(clusters) < _MIN_CLUSTERS:
            return _summary("single_cluster", None, [], (n, len(clusters), seed))
        estimate = _evaluate(statistic, [row for rows in clusters for row in rows])
        draws = numpy.random.default_rng(seed).integers(0, len(clusters), size=(n, len(clusters)))
        replicates = [_replicate(clusters, statistic, draw) for draw in draws]
        valid = [value for value in replicates if value is not None]
        enough = len(valid) >= _MIN_VALID_SHARE * n and len(valid) >= _MIN_CLUSTERS
        status: BootstrapStatus = "ok" if enough else "unstable"
        return _summary(status, estimate, valid, (n, len(clusters), seed))


def _replicate[Row](
    clusters: Sequence[Sequence[Row]],
    statistic: Callable[[Sequence[Row]], float | None],
    draw: numpy.ndarray,
) -> float | None:
    return _evaluate(statistic, [row for index in draw for row in clusters[int(index)]])


def _evaluate[Row](
    statistic: Callable[[Sequence[Row]], float | None], rows: Sequence[Row]
) -> float | None:
    try:
        value = statistic(rows)
    except (ContractViolation, ArithmeticError, ValueError):
        return None
    if value is None or not math.isfinite(value):
        return None
    return float(value)


def _summary(
    status: BootstrapStatus,
    estimate: float | None,
    valid: Sequence[float],
    sizes: tuple[int, int, int],
) -> BootstrapSummary:
    """``sizes`` é (reamostragens pedidas, repositórios, semente)."""
    n, n_clusters, seed = sizes
    if status != "ok":
        return BootstrapSummary(status, None, None, None, None, n, len(valid), n_clusters, seed)
    low, high = numpy.percentile(valid, [_LOWER_PERCENTILE, _UPPER_PERCENTILE])
    return BootstrapSummary(
        status,
        estimate,
        float(numpy.std(valid, ddof=1)),
        float(low),
        float(high),
        n,
        len(valid),
        n_clusters,
        seed,
    )
