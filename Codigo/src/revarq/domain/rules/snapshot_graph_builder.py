"""Monta o grafo de um snapshot a partir da extração bruta e do layout congelado.

Regras (protocolo 6.1 e 6.2):

- só entram arestas entre arquivos **rastreados** e **de produção** (``classify_file``), sem
  auto-aresta nem duplicata; o resto é descartado, não gravado;
- o módulo de cada ponta vem do layout congelado, aplicado por caminho (nunca recalculado por
  commit); uma ponta de produção sem módulo dá aresta ``ignorada``;
- o registro dos imports não resolvidos (L14) tem uma linha por tipo, mesmo com zero, e conta só
  imports de arquivos que têm módulo, os mesmos que podem gerar uma aresta medida;
- ``snapshot_modulos`` tem uma linha por módulo do layout, com zero se o módulo não existe ainda.
"""

from collections import Counter
from collections.abc import Collection, Iterable
from typing import Final

from revarq.domain.errors import PermanentError
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.frozen_layout import FrozenLayout
from revarq.domain.models.import_edges import UnresolvedKind
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.snapshot_coverage_record import SnapshotCoverageRecord
from revarq.domain.models.snapshot_edge_record import SnapshotEdgeKind, SnapshotEdgeRecord
from revarq.domain.models.snapshot_extraction import SnapshotExtraction, UnresolvedImport
from revarq.domain.models.snapshot_graph import SnapshotGraph
from revarq.domain.models.snapshot_module_record import SnapshotModuleRecord
from revarq.domain.models.unresolved_import_record import UnresolvedImportRecord
from revarq.domain.rules.file_classification import classify_file

__all__ = ["MAX_EXAMPLES", "build_snapshot_graph"]

MAX_EXAMPLES: Final = 5


def build_snapshot_graph(
    repo: RepoId,
    window: int,
    extraction: SnapshotExtraction,
    files: Collection[str],
    layout: FrozenLayout,
) -> SnapshotGraph:
    """Grafo do snapshot; sem o registro de não resolvidos na extração, a unidade falha."""
    if extraction.unresolved is None:
        raise PermanentError(
            f"{repo.value}@W{window}: {extraction.tool} produced no unresolved-imports log; "
            "the log is mandatory (L14)"
        )
    tracked = frozenset(files)
    return SnapshotGraph(
        repo,
        window,
        _edge_rows(repo, window, extraction, tracked, layout),
        _log_rows(repo, window, extraction.unresolved, layout, tracked),
        _module_rows(repo, window, tracked, layout),
        _coverage_row(repo, window, extraction, tracked, layout),
    )


def _edge_rows(
    repo: RepoId,
    window: int,
    extraction: SnapshotExtraction,
    tracked: frozenset[str],
    layout: FrozenLayout,
) -> tuple[SnapshotEdgeRecord, ...]:
    return tuple(
        _edge_row(repo, window, edge, extraction.tool, layout)
        for edge in extraction.edges
        if _is_measurable(edge, tracked, layout)
    )


def _is_measurable(edge: FileEdge, tracked: frozenset[str], layout: FrozenLayout) -> bool:
    return edge.source != edge.target and all(
        path in tracked and classify_file(path, layout.language).is_production
        for path in (edge.source, edge.target)
    )


def _edge_row(
    repo: RepoId, window: int, edge: FileEdge, tool: str, layout: FrozenLayout
) -> SnapshotEdgeRecord:
    source_module = layout.module_of(edge.source)
    target_module = layout.module_of(edge.target)
    return SnapshotEdgeRecord(
        repo,
        window,
        edge.source,
        edge.target,
        source_module,
        target_module,
        SnapshotEdgeKind.of(source_module, target_module),
        tool,
    )


def _log_rows(
    repo: RepoId,
    window: int,
    unresolved: Iterable[UnresolvedImport],
    layout: FrozenLayout,
    tracked: frozenset[str],
) -> tuple[UnresolvedImportRecord, ...]:
    measured = [
        item
        for item in unresolved
        if item.source in tracked and layout.module_of(item.source) is not None
    ]
    return tuple(
        _log_row(repo, window, kind, [item for item in measured if item.kind is kind])
        for kind in UnresolvedKind
    )


def _log_row(
    repo: RepoId, window: int, kind: UnresolvedKind, items: list[UnresolvedImport]
) -> UnresolvedImportRecord:
    examples = sorted({item.specifier for item in items})[:MAX_EXAMPLES]
    return UnresolvedImportRecord(repo, window, kind, len(items), tuple(examples))


def _module_rows(
    repo: RepoId, window: int, tracked: frozenset[str], layout: FrozenLayout
) -> tuple[SnapshotModuleRecord, ...]:
    counts = Counter(layout.module_of(path) for path in tracked)
    return tuple(
        SnapshotModuleRecord(repo, window, module.name, counts.get(module.name, 0))
        for module in layout.modules
    )


def _coverage_row(
    repo: RepoId,
    window: int,
    extraction: SnapshotExtraction,
    tracked: frozenset[str],
    layout: FrozenLayout,
) -> SnapshotCoverageRecord:
    """Arquivos de produção com módulo e os que o extrator não leu (erro de sintaxe)."""
    production = sum(layout.module_of(path) is not None for path in tracked)
    unparsed = sum(
        path in tracked and layout.module_of(path) is not None for path in extraction.unparsed
    )
    return SnapshotCoverageRecord(repo, window, production, unparsed)
