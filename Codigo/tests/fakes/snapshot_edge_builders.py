"""Fábricas das linhas de ``arestas_snapshot``, ``nao_resolvidos`` e ``snapshot_modulos``."""

from dataclasses import replace
from typing import Any

from revarq.domain.models.import_edges import UnresolvedKind
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.snapshot_edge_record import SnapshotEdgeKind, SnapshotEdgeRecord
from revarq.domain.models.snapshot_module_record import SnapshotModuleRecord
from revarq.domain.models.unresolved_import_record import UnresolvedImportRecord

__all__ = ["edge_row", "full_log", "log_row", "module_count_row"]


def edge_row(
    source: str = "src/pkg/a.py",
    target: str = "src/pkg/api/b.py",
    full_name: str = "o/r",
    window: int = 24,
    **overrides: Any,
) -> SnapshotEdgeRecord:
    default = SnapshotEdgeRecord(
        repo_id=RepoId.from_full_name(full_name),
        window=window,
        source_file=source,
        target_file=target,
        source_module="core",
        target_module="pkg.api",
        kind=SnapshotEdgeKind.BETWEEN,
        extractor="grimp 3.0",
    )
    return replace(default, **overrides)


def log_row(
    kind: UnresolvedKind = UnresolvedKind.WORKSPACE,
    count: int = 0,
    full_name: str = "o/r",
    window: int = 24,
    examples: tuple[str, ...] = (),
) -> UnresolvedImportRecord:
    return UnresolvedImportRecord(RepoId.from_full_name(full_name), window, kind, count, examples)


def full_log(
    full_name: str = "o/r", window: int = 24, **counts: int
) -> tuple[UnresolvedImportRecord, ...]:
    """As três linhas do registro de um snapshot; ``counts`` por tipo (``workspace=2``)."""
    kinds = {
        "workspace": UnresolvedKind.WORKSPACE,
        "alias": UnresolvedKind.ALIAS,
        "externo": UnresolvedKind.EXTERNAL,
    }
    return tuple(
        log_row(
            kind,
            counts.get(name, 0),
            full_name,
            window,
            tuple(f"x{i}" for i in range(min(counts.get(name, 0), 5))),
        )
        for name, kind in kinds.items()
    )


def module_count_row(
    module: str = "core", file_count: int = 3, full_name: str = "o/r", window: int = 24
) -> SnapshotModuleRecord:
    return SnapshotModuleRecord(RepoId.from_full_name(full_name), window, module, file_count)
