"""Estrutura de módulos (v1.3, 6.2 e 6.3): fronteira, arestas entre módulos, churn e crescimento."""

from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from statistics import mean

from revarq.domain.errors import ContractViolation
from revarq.domain.metrics.instability import instability

__all__ = [
    "Edge",
    "InstabilityChange",
    "between_edges",
    "boundary",
    "churn_added",
    "churn_between",
    "churn_total",
    "mean_instability",
    "relative_growth",
    "truncate",
    "within_edges",
]

type Edge = tuple[str, str]
"""Aresta arquivo→arquivo entre arquivos de produção (importador, importado)."""

type ModuleOf = Callable[[str], str | None]
"""O módulo de um arquivo, ou ``None`` se o arquivo não pertence a nenhum."""


def between_edges(edges: Iterable[Edge], module_of: ModuleOf) -> frozenset[Edge]:
    """As arestas ``entre``: origem e destino em módulos diferentes, ambos com módulo.

    As ``dentro`` (mesmo módulo) ficam de fora; só elas somam ``churn_total``.
    """
    kept: set[Edge] = set()
    for source, target in edges:
        a, b = module_of(source), module_of(target)
        if a is not None and b is not None and a != b:
            kept.add((source, target))
    return frozenset(kept)


def boundary(edges: Collection[Edge], module_of: ModuleOf) -> Mapping[str, int]:
    """``b`` de cada módulo: arestas ``entre`` que entram nele ou saem dele.

    A soma dos ``b`` é o dobro do número de arestas ``entre`` (``E_k = soma(b) / 2``).
    """
    counts: Counter[str] = Counter()
    for source, target in between_edges(edges, module_of):
        for file in (source, target):
            module = module_of(file)
            if module is not None:
                counts[module] += 1
    return dict(counts)


def _between_sets(
    before: Collection[Edge],
    after: Collection[Edge],
    module: str,
    module_of: ModuleOf,
    renames: Mapping[str, str] | None,
) -> tuple[set[Edge], set[Edge]]:
    """As arestas ``entre`` com origem no módulo antes (já com as renomeações) e depois."""
    moved = renames or {}
    renamed = {(moved.get(s, s), moved.get(t, t)) for s, t in before}
    old = {e for e in between_edges(renamed, module_of) if module_of(e[0]) == module}
    new = {e for e in between_edges(after, module_of) if module_of(e[0]) == module}
    return old, new


def churn_between(
    before: Collection[Edge],
    after: Collection[Edge],
    module: str,
    module_of: ModuleOf,
    renames: Mapping[str, str] | None = None,
) -> int:
    """``churn_entre(m, a→b)``: tamanho da diferença simétrica das arestas ``entre`` com origem em
    arquivos do módulo ``m``, depois de mapear as renomeações (``git diff -M``, 50%) de ``a`` para
    ``b``. ``module_of`` é o layout congelado do snapshot final.
    """
    old, new = _between_sets(before, after, module, module_of, renames)
    return len(old ^ new)


def churn_added(
    before: Collection[Edge],
    after: Collection[Edge],
    module: str,
    module_of: ModuleOf,
    renames: Mapping[str, str] | None = None,
) -> int:
    """Metade do ``churn_entre`` que cria acoplamento: as arestas ``entre`` com origem no módulo que
    existem em ``b`` e não existiam em ``a``. ``churn_entre`` = adicionadas + removidas."""
    old, new = _between_sets(before, after, module, module_of, renames)
    return len(new - old)


def within_edges(edges: Iterable[Edge], module_of: ModuleOf) -> frozenset[Edge]:
    """As arestas ``dentro``: origem e destino no mesmo módulo."""
    kept: set[Edge] = set()
    for source, target in edges:
        a, b = module_of(source), module_of(target)
        if a is not None and a == b:
            kept.add((source, target))
    return frozenset(kept)


def churn_total(
    before: Collection[Edge],
    after: Collection[Edge],
    module: str,
    module_of: ModuleOf,
    renames: Mapping[str, str] | None = None,
) -> int:
    """``churn_total(m, a→b)``: o ``churn_entre`` mais o das arestas ``dentro`` do módulo."""
    moved = renames or {}
    renamed = {(moved.get(s, s), moved.get(t, t)) for s, t in before}
    old = {e for e in within_edges(renamed, module_of) if module_of(e[0]) == module}
    new = {e for e in within_edges(after, module_of) if module_of(e[0]) == module}
    return churn_between(before, after, module, module_of, renames) + len(old ^ new)


def relative_growth(edges_before: int, edges_after: int) -> float | None:
    """``g = (E_{k+1} - E_k) / E_k``; ``None`` (``NA``) quando ``E_k = 0``."""
    if edges_before < 0 or edges_after < 0:
        raise ContractViolation("edge counts must be non-negative")
    if edges_before == 0:
        return None
    return (edges_after - edges_before) / edges_before


def mean_instability(coupling: Iterable[tuple[int, int]]) -> float | None:
    """``ASI``: média de ``I = Ce/(Ca+Ce)`` dos módulos em que ``I`` está definido.

    Cada par é ``(Ca, Ce)`` com módulos distintos contados. ``None`` se nenhum módulo tem ``I``.
    """
    defined = [value for ca, ce in coupling if (value := instability(ca, ce)) is not None]
    return mean(defined) if defined else None


def truncate(values: Sequence[float], low: float = 1.0, high: float = 99.0) -> list[float]:
    """Trunca (winsoriza) nos percentis ``low`` e ``high`` dos próprios valores (p1/p99).

    Usa interpolação linear entre os valores ordenados. Lista vazia continua vazia.
    """
    if not 0 <= low <= high <= 100:  # noqa: PLR2004 - percentis
        raise ContractViolation("percentiles must satisfy 0 <= low <= high <= 100")
    if not values:
        return []
    lower, upper = _percentile(values, low), _percentile(values, high)
    return [min(max(value, lower), upper) for value in values]


def _percentile(values: Sequence[float], percent: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * percent / 100
    floor = int(position)
    ceil = min(floor + 1, len(ordered) - 1)
    return ordered[floor] + (ordered[ceil] - ordered[floor]) * (position - floor)


@dataclass(frozen=True, slots=True)
class InstabilityChange:
    """``ΔI`` do repositório, secundário e descritivo: ``ASI_b - ASI_a``."""

    before: float | None
    after: float | None

    @property
    def value(self) -> float | None:
        if self.before is None or self.after is None:
            return None
        return self.after - self.before
