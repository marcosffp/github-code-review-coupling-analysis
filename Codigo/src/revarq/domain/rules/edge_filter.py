"""Filtro de arestas internas de produção (seção 3.5), comum às três linguagens."""

from collections.abc import Collection, Iterable

from revarq.domain.models.file_edge import FileEdge
from revarq.domain.rules.production_files import ProductionFileClassifier

__all__ = ["internal_production_edges"]


def internal_production_edges(
    edges: Iterable[FileEdge],
    files: Collection[str],
    classifier: ProductionFileClassifier,
) -> tuple[FileEdge, ...]:
    """Mantém arestas entre arquivos rastreados de produção, sem auto-arestas nem duplicatas."""
    tracked = frozenset(files)
    kept = {edge for edge in edges if _is_internal_production(edge, tracked, classifier)}
    return tuple(sorted(kept))


def _is_internal_production(
    edge: FileEdge, tracked: frozenset[str], classifier: ProductionFileClassifier
) -> bool:
    if edge.source == edge.target:
        return False
    return all(_is_tracked_production(path, tracked, classifier) for path in _ends(edge))


def _ends(edge: FileEdge) -> tuple[str, str]:
    return edge.source, edge.target


def _is_tracked_production(
    path: str, tracked: frozenset[str], classifier: ProductionFileClassifier
) -> bool:
    return path in tracked and classifier.is_production(path)
