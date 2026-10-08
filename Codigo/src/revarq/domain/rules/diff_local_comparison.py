"""Comparação da extração local ao diff com a completa, para um PR (protocolo 7.9, G5 e G6)."""

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from enum import StrEnum

from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.frozen_layout import FrozenLayout
from revarq.domain.rules.pr_edge_responses import EdgeKind, edge_kind

__all__ = ["EdgeComparison", "compare_extractions"]

_PLACES = 4


class _Side(StrEnum):
    PARENT = "pai"
    MERGE = "merge"


type _SidedEdge = tuple[_Side, FileEdge]


@dataclass(frozen=True, slots=True)
class EdgeComparison:
    """Contagens da comparação; veja ``DiffLocalRecord`` para o significado de cada uma."""

    local_edges: int
    full_edges: int
    only_local: int
    only_full: int
    agreement: float
    local_churn: int
    full_churn: int
    outside_diff_edges: int


def compare_extractions(  # noqa: PLR0913 - um argumento por conjunto de arestas comparado
    layout: FrozenLayout,
    *,
    local_before: Iterable[FileEdge],
    local_after: Iterable[FileEdge],
    full_before: Iterable[FileEdge],
    full_after: Iterable[FileEdge],
    changed_before: Collection[str],
    changed_after: Collection[str],
) -> EdgeComparison:
    """Compara as arestas locais com as completas restritas às origens alteradas.

    ``local_*`` são as arestas de saída dos arquivos alterados, no commit pai e no de merge;
    ``full_*`` são **todas** as arestas medidas da extração completa de cada commit.
    ``changed_before`` e ``changed_after`` são os caminhos alterados no pai e no merge (o caminho
    antigo de uma renomeação fica só no pai). Todas as arestas passam antes pelo layout
    congelado: a ``ignorada`` (uma ponta sem módulo) sai, como nas respostas do PR.

    As arestas comparadas levam o lado de onde vieram, então uma aresta presente só no pai de um
    lado e só no merge do outro conta como desacordo. A concordância é a razão entre as arestas
    dos dois lados e a união (1 se as duas listas são vazias). ``outside_diff_edges`` conta as
    arestas que a extração completa viu mudar (diferença simétrica dos dois commits, em qualquer
    origem) cuja origem não é um arquivo alterado pelo PR.
    """
    parent_full = _measured(layout, full_before)
    merge_full = _measured(layout, full_after)
    local_parent = _measured(layout, local_before)
    local_merge = _measured(layout, local_after)
    local = _sided(local_parent, local_merge)
    full = _sided(
        _from_sources(parent_full, changed_before), _from_sources(merge_full, changed_after)
    )
    both = local & full
    union = local | full
    return EdgeComparison(
        local_edges=len(local),
        full_edges=len(full),
        only_local=len(local - full),
        only_full=len(full - local),
        agreement=round(len(both) / len(union), _PLACES) if union else 1.0,
        local_churn=len(local_parent ^ local_merge),
        full_churn=len(
            _from_sources(parent_full, changed_before) ^ _from_sources(merge_full, changed_after)
        ),
        outside_diff_edges=_outside(parent_full ^ merge_full, {*changed_before, *changed_after}),
    )


def _measured(layout: FrozenLayout, edges: Iterable[FileEdge]) -> frozenset[FileEdge]:
    return frozenset(edge for edge in edges if edge_kind(layout, edge) is not EdgeKind.IGNORED)


def _from_sources(edges: frozenset[FileEdge], sources: Collection[str]) -> frozenset[FileEdge]:
    return frozenset(edge for edge in edges if edge.source in sources)


def _sided(parent: Iterable[FileEdge], merge: Iterable[FileEdge]) -> frozenset[_SidedEdge]:
    return frozenset(
        [(_Side.PARENT, edge) for edge in parent] + [(_Side.MERGE, edge) for edge in merge]
    )


def _outside(changed: Iterable[FileEdge], paths: Collection[str]) -> int:
    return sum(1 for edge in changed if edge.source not in paths)
