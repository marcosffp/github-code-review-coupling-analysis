"""Medidas de estrutura do último snapshot de um candidato (protocolo 5.5 e 5.6).

Tudo sai do layout congelado, das listas de arquivos e da extração bruta; nada aqui toca disco,
git ou a ferramenta de extração.
"""

from collections import Counter
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import Final

from revarq.domain.models.frozen_layout import FrozenLayout
from revarq.domain.models.import_edges import UnresolvedKind
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.snapshot_edge_record import SnapshotEdgeKind, SnapshotEdgeRecord
from revarq.domain.models.snapshot_extraction import SnapshotExtraction
from revarq.domain.models.structure_measures import StructureMeasures
from revarq.domain.rules.snapshot_graph_builder import build_snapshot_graph

__all__ = ["PilotTimings", "measure_structure"]

_WINDOW_PLACEHOLDER: Final = 1  # o grafo do snapshot exige uma janela; aqui ela não é usada
_COUNTED_UNRESOLVED: Final = frozenset({UnresolvedKind.WORKSPACE, UnresolvedKind.ALIAS})


@dataclass(frozen=True, slots=True)
class PilotTimings:
    """O que o piloto mediu fora do grafo: tempo de extração e conferência do ``git diff``."""

    extraction_seconds: float
    diff_checked: int
    diff_matches: int


def measure_structure(  # noqa: PLR0913, PLR0917 - um insumo por fonte de medida
    repo: RepoId,
    layout: FrozenLayout,
    last_files: Collection[str],
    first_files: Collection[str],
    extraction: SnapshotExtraction,
    pilot: PilotTimings,
    production_loc: int | None = None,
) -> StructureMeasures:
    """Medidas do candidato: ``layout`` é o do último snapshot, ``extraction`` a desse snapshot.

    ``production_loc`` vem de quem leu os arquivos (este módulo não toca disco).
    ``first_files`` são os arquivos rastreados do primeiro snapshot; o layout congelado é
    aplicado a eles por caminho, sem recalcular módulos.
    """
    owned = _files_per_module(layout, last_files)
    graph = build_snapshot_graph(repo, _WINDOW_PLACEHOLDER, extraction, last_files, layout)
    edges = [edge for edge in graph.edges if edge.kind is not SnapshotEdgeKind.IGNORED]
    out_edge_sources = {edge.source_file for edge in edges}
    internal_sources = out_edge_sources | _workspace_sources(extraction, last_files, layout)
    return StructureMeasures(
        language=layout.language,
        module_count=len(layout.modules),
        production_files=sum(owned.values()),
        largest_module_files=max(owned.values(), default=0),
        measured_edges=len(edges),
        cross_edges=sum(edge.kind is SnapshotEdgeKind.BETWEEN for edge in edges),
        retained_modules=_retained(layout, first_files),
        files_with_internal_import=len(internal_sources),
        files_with_out_edge=len(out_edge_sources),
        unresolved_imports=sum(
            row.count for row in graph.unresolved if row.kind in _COUNTED_UNRESOLVED
        ),
        extraction_seconds=pilot.extraction_seconds,
        diff_checked=pilot.diff_checked,
        diff_matches=pilot.diff_matches,
        unparsed_files=_unparsed_production(extraction, last_files, layout),
        modules_with_cross_edge=len(_modules_with_cross_edge(graph.edges)),
        production_loc=production_loc,
    )


def _modules_with_cross_edge(edges: Iterable[SnapshotEdgeRecord]) -> set[str]:
    """Módulos que aparecem numa aresta ``entre``: neles ``Ca + Ce > 0`` e ``I`` está definido."""
    modules: set[str] = set()
    for edge in edges:
        if edge.kind is SnapshotEdgeKind.BETWEEN:
            modules.update(m for m in (edge.source_module, edge.target_module) if m is not None)
    return modules


def _unparsed_production(
    extraction: SnapshotExtraction, files: Collection[str], layout: FrozenLayout
) -> int:
    """Arquivos de produção (com módulo) que o extrator não conseguiu ler."""
    tracked = frozenset(files)
    return sum(
        path in tracked and layout.module_of(path) is not None for path in extraction.unparsed
    )


def _files_per_module(layout: FrozenLayout, files: Iterable[str]) -> Counter[str]:
    owners = (layout.module_of(path) for path in files)
    return Counter(owner for owner in owners if owner is not None)


def _retained(layout: FrozenLayout, first_files: Iterable[str]) -> int:
    """Módulos do layout congelado que já têm arquivo de produção no primeiro snapshot."""
    present = set(_files_per_module(layout, first_files))
    return sum(module.name in present for module in layout.modules)


def _workspace_sources(
    extraction: SnapshotExtraction, files: Collection[str], layout: FrozenLayout
) -> set[str]:
    """Origens com módulo que têm import interno sem arquivo (``workspace``), logo sem aresta."""
    tracked = frozenset(files)
    return {
        item.source
        for item in extraction.unresolved or ()
        if item.kind is UnresolvedKind.WORKSPACE
        and item.source in tracked
        and layout.module_of(item.source) is not None
    }
