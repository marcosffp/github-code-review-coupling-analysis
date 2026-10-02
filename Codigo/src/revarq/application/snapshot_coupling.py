"""Grafo de acoplamento de um commit: arestas de produção e Ca/Ce por módulo."""

from collections.abc import Iterable

from revarq.application.code_snapshot import CodeSnapshot
from revarq.domain.metrics.coupling_aggregator import ModuleCoupling, aggregate_coupling
from revarq.domain.models.extraction import Extraction
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.rules.edge_filter import internal_production_edges
from revarq.domain.rules.production_files import ProductionFileClassifier
from revarq.ports.dependency_extractor import DependencyExtractor

__all__ = ["module_coupling", "production_edges"]


def production_edges(
    snapshot: CodeSnapshot,
    extractor: DependencyExtractor,
    classifier: ProductionFileClassifier,
) -> Extraction:
    """Extrai as arestas do snapshot e mantém só as internas de produção."""
    raw = extractor.extract(snapshot.root, snapshot.files)
    edges = internal_production_edges(raw.edges, snapshot.files, classifier)
    return Extraction(raw.tool, edges, raw.unresolved)


def module_coupling(snapshot: CodeSnapshot, edges: Iterable[FileEdge]) -> dict[str, ModuleCoupling]:
    """Ca, Ce e I de cada módulo do layout, ordenados pelo nome do módulo."""
    pairs = ((edge.source, edge.target) for edge in edges)
    coupling = aggregate_coupling(pairs, snapshot.layout)
    return dict(sorted(coupling.items()))
