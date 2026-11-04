"""Churn, instabilidade e ΔI de um módulo entre dois snapshots (v1.3, 6.3 e 7.1 RQ3).

Tudo é função pura das arestas dos dois snapshots e do módulo dono de cada arquivo (o layout
congelado do snapshot final). Um módulo sem arquivo de produção em um dos snapshots é ``NA``
(``modulo_ausente``), e um snapshot ausente ou com cobertura de parse abaixo de 90% também
(``snapshot_indisponivel``): nunca 0.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Final

from revarq.domain.study.structure import (
    Edge,
    ModuleOf,
    between_edges,
    churn_added,
    churn_between,
    churn_total,
)

__all__ = [
    "MODULE_ABSENT",
    "SNAPSHOT_UNAVAILABLE",
    "ModulePair",
    "SnapshotView",
    "instability_of",
    "module_pair",
]

MODULE_ABSENT: Final = "modulo_ausente"
SNAPSHOT_UNAVAILABLE: Final = "snapshot_indisponivel"


@dataclass(frozen=True, slots=True)
class SnapshotView:
    """O que a métrica precisa de um snapshot: se vale, as arestas ``entre`` e ``dentro`` e os
    arquivos de produção por módulo."""

    usable: bool
    edges: frozenset[Edge]
    within: frozenset[Edge]
    module_files: Mapping[str, int]


@dataclass(frozen=True, slots=True)
class ModulePair:
    """Um módulo num par de snapshots ``(S_a, S_b)``; ``na_reason`` explica o ``NA``."""

    module: str
    files_before: int | None
    churn_between: int | None
    churn_total: int | None
    instability_before: float | None
    instability_after: float | None
    na_reason: str | None
    churn_added: int | None = None

    @property
    def delta_i(self) -> float | None:
        if self.instability_before is None or self.instability_after is None:
            return None
        return self.instability_after - self.instability_before


def instability_of(edges: Collection[Edge], module: str, module_of: ModuleOf) -> float | None:
    """``I = Ce / (Ca + Ce)``, com ``Ca`` e ``Ce`` contando módulos **distintos**; ``None`` se
    ``Ca + Ce = 0``."""
    afferent: set[str] = set()
    efferent: set[str] = set()
    for source, target in between_edges(edges, module_of):
        a, b = module_of(source), module_of(target)
        if b == module and a is not None:
            afferent.add(a)
        if a == module and b is not None:
            efferent.add(b)
    total = len(afferent) + len(efferent)
    return None if total == 0 else len(efferent) / total


def module_pair(
    module: str,
    before: SnapshotView,
    after: SnapshotView,
    module_of: ModuleOf,
    renames: Mapping[str, str] | None = None,
) -> ModulePair:
    """Churn e ΔI do ``module`` de ``before`` a ``after``, com o layout em ``module_of``."""
    if not before.usable or not after.usable:
        return ModulePair(module, None, None, None, None, None, SNAPSHOT_UNAVAILABLE)
    files_before = before.module_files.get(module, 0)
    if files_before == 0 or after.module_files.get(module, 0) == 0:
        return ModulePair(module, files_before or None, None, None, None, None, MODULE_ABSENT)
    both_before, both_after = before.edges | before.within, after.edges | after.within
    return ModulePair(
        module,
        files_before,
        churn_between(before.edges, after.edges, module, module_of, renames),
        churn_total(both_before, both_after, module, module_of, renames),
        instability_of(before.edges, module, module_of),
        instability_of(after.edges, module, module_of),
        None,
        churn_added(before.edges, after.edges, module, module_of, renames),
    )
