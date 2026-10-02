"""Agregação das arestas entre arquivos em acoplamento por módulo."""

from collections.abc import Iterable
from dataclasses import dataclass

from revarq.domain.metrics.instability import instability
from revarq.domain.models.module_layout import ModuleLayout

__all__ = ["ModuleCoupling", "aggregate_coupling"]


@dataclass(frozen=True, slots=True)
class ModuleCoupling:
    afferent: int
    efferent: int
    instability: float | None


def aggregate_coupling(
    edges: Iterable[tuple[str, str]], layout: ModuleLayout
) -> dict[str, ModuleCoupling]:
    """Agrega arestas arquivo -> arquivo em Ca, Ce e I por módulo.

    Ca e Ce contam módulos vizinhos distintos, não arestas. Arestas cuja origem
    ou destino não pertence a nenhum módulo, e arestas internas a um módulo,
    são ignoradas. Todo módulo do layout aparece no resultado.
    """
    module_edges = _distinct_module_edges(edges, layout)
    return {module: _coupling_of(module, module_edges) for module in layout.modules}


def _distinct_module_edges(
    edges: Iterable[tuple[str, str]], layout: ModuleLayout
) -> set[tuple[str, str]]:
    module_edges: set[tuple[str, str]] = set()
    for source_file, target_file in edges:
        source = layout.module_of(source_file)
        target = layout.module_of(target_file)
        if source is not None and target is not None and source != target:
            module_edges.add((source, target))
    return module_edges


def _coupling_of(module: str, module_edges: set[tuple[str, str]]) -> ModuleCoupling:
    afferent = sum(1 for _, target in module_edges if target == module)
    efferent = sum(1 for source, _ in module_edges if source == module)
    return ModuleCoupling(afferent, efferent, instability(afferent, efferent))
