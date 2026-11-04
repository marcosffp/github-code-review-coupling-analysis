"""``SnapshotGraphStore`` sobre qualquer backend de storage (CSV ou SQLite)."""

from typing import Any

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.schemas.snapshot_edges import (
    SNAPSHOT_COVERAGE_SCHEMA,
    SNAPSHOT_EDGES_SCHEMA,
    SNAPSHOT_MODULES_SCHEMA,
    UNRESOLVED_IMPORTS_SCHEMA,
)
from revarq.adapters.storage.unit_write import UnitWrite
from revarq.domain.models.snapshot_graph import SnapshotGraph

__all__ = ["StorageSnapshotGraphStore"]


class StorageSnapshotGraphStore:
    """Grava o grafo de um snapshot no integrante ``suffix``, com a garantia da porta.

    A atomicidade vem de ``StorageBackend.write_unit``; este objeto só decide a ordem: arestas
    e módulos primeiro e o registro de não resolvidos por último.
    """

    def __init__(self, backend: StorageBackend, suffix: str) -> None:
        self._backend = backend
        self._suffix = suffix

    def save(self, graph: SnapshotGraph) -> None:
        scope = {"repo_id": graph.repo_id, "window": graph.window}
        writes: list[UnitWrite[Any]] = [
            UnitWrite(SNAPSHOT_EDGES_SCHEMA, scope, graph.edges),
            UnitWrite(SNAPSHOT_MODULES_SCHEMA, scope, graph.modules),
            UnitWrite(
                SNAPSHOT_COVERAGE_SCHEMA,
                scope,
                () if graph.coverage is None else (graph.coverage,),
            ),
            UnitWrite(UNRESOLVED_IMPORTS_SCHEMA, scope, graph.unresolved),
        ]
        self._backend.write_unit(self._suffix, writes)
