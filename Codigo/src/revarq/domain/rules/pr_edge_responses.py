"""Respostas de acoplamento em camadas de um PR (protocolo 6.2 e 6.3, lições L2 e L19)."""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.frozen_layout import FrozenLayout

__all__ = ["EdgeKind", "EdgeResponses", "edge_kind", "layered_responses"]


class EdgeKind(StrEnum):
    """Camada de uma aresta pelo layout congelado aplicado às duas pontas, por caminho."""

    WITHIN = "intra"
    BETWEEN = "entre"
    IGNORED = "ignorada"


@dataclass(frozen=True, slots=True)
class EdgeResponses:
    """Churn do PR nas camadas e a variação líquida da fronteira.

    ``total = between + within`` por construção: a aresta ``ignorada`` não entra em nenhuma
    resposta. ``boundary_delta`` é ``entre`` adicionadas menos ``entre`` removidas, então
    ``|boundary_delta| <= between``.
    """

    total: int
    between: int
    within: int
    boundary_delta: int


def edge_kind(layout: FrozenLayout, edge: FileEdge) -> EdgeKind:
    """``intra`` (mesmo módulo), ``entre`` (módulos diferentes) ou ``ignorada`` (sem módulo)."""
    origin = layout.module_of(edge.source)
    destination = layout.module_of(edge.target)
    if origin is None or destination is None:
        return EdgeKind.IGNORED
    return EdgeKind.WITHIN if origin == destination else EdgeKind.BETWEEN


def layered_responses(
    layout: FrozenLayout, before: Iterable[FileEdge], after: Iterable[FileEdge]
) -> EdgeResponses:
    """Compara os conjuntos de arestas do commit pai e do commit de merge.

    Cada aresta (origem, destino) é contada **uma vez**, na diferença simétrica dos dois
    conjuntos, e classificada pelo par de módulos das suas pontas. Arestas iguais nos dois
    lados não contam, e as ``ignoradas`` ficam fora de todas as respostas.
    """
    before_set = frozenset(before)
    after_set = frozenset(after)
    added = _counts(layout, after_set - before_set)
    removed = _counts(layout, before_set - after_set)
    between = added[EdgeKind.BETWEEN] + removed[EdgeKind.BETWEEN]
    within = added[EdgeKind.WITHIN] + removed[EdgeKind.WITHIN]
    return EdgeResponses(
        total=between + within,
        between=between,
        within=within,
        boundary_delta=added[EdgeKind.BETWEEN] - removed[EdgeKind.BETWEEN],
    )


def _counts(layout: FrozenLayout, edges: Iterable[FileEdge]) -> dict[EdgeKind, int]:
    counts = dict.fromkeys(EdgeKind, 0)
    for edge in edges:
        counts[edge_kind(layout, edge)] += 1
    return counts
