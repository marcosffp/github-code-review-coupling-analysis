from collections.abc import Callable
from pathlib import Path

import pytest

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schemas.snapshot_edges import (
    SNAPSHOT_EDGES_SCHEMA,
    SNAPSHOT_MODULES_SCHEMA,
    UNRESOLVED_IMPORTS_SCHEMA,
)
from revarq.adapters.storage.snapshot_graph_store import StorageSnapshotGraphStore
from revarq.adapters.storage.sqlite.sqlite_storage_backend import SqliteStorageBackend
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.snapshot_graph import SnapshotGraph
from tests.fakes.snapshot_edge_builders import edge_row, full_log, module_count_row

type _Factory = Callable[[Path], StorageBackend]

_FACTORIES: dict[str, _Factory] = {"csv": CsvStorageBackend, "sqlite": SqliteStorageBackend}


@pytest.fixture(params=sorted(_FACTORIES))
def backend(request: pytest.FixtureRequest, tmp_path: Path) -> StorageBackend:
    return _FACTORIES[request.param](tmp_path)


def _graph(full_name: str = "o/r", window: int = 24, *, extra: str = "") -> SnapshotGraph:
    return SnapshotGraph(
        RepoId.from_full_name(full_name),
        window,
        (
            edge_row(f"src/pkg/a{extra}.py", "src/pkg/api/b.py", full_name, window),
            edge_row(f"src/pkg/c{extra}.py", "src/pkg/api/b.py", full_name, window),
        ),
        full_log(full_name, window, workspace=1),
        (module_count_row("core", 3, full_name, window),),
    )


def _rows(backend: StorageBackend) -> tuple[int, int, int]:
    return (
        len(backend.reader(SNAPSHOT_EDGES_SCHEMA, "P1").read_all()),
        len(backend.reader(UNRESOLVED_IMPORTS_SCHEMA, "P1").read_all()),
        len(backend.reader(SNAPSHOT_MODULES_SCHEMA, "P1").read_all()),
    )


def test_a_graph_is_saved_in_the_three_tables(backend: StorageBackend) -> None:
    StorageSnapshotGraphStore(backend, "P1").save(_graph())

    assert _rows(backend) == (2, 3, 1)


def test_saving_again_replaces_only_that_snapshot(backend: StorageBackend) -> None:
    store = StorageSnapshotGraphStore(backend, "P1")
    store.save(_graph(window=1))
    store.save(_graph(window=2))
    store.save(_graph("o/x", 2))

    store.save(_graph(window=2, extra="2"))

    edges = backend.reader(SNAPSHOT_EDGES_SCHEMA, "P1").read_all()
    assert sorted((e.repo_id.value, e.window, e.source_file) for e in edges) == [
        ("o__r", 1, "src/pkg/a.py"),
        ("o__r", 1, "src/pkg/c.py"),
        ("o__r", 2, "src/pkg/a2.py"),
        ("o__r", 2, "src/pkg/c2.py"),
        ("o__x", 2, "src/pkg/a.py"),
        ("o__x", 2, "src/pkg/c.py"),
    ]
    assert _rows(backend) == (6, 9, 3)


def test_a_graph_without_edges_still_writes_its_log(backend: StorageBackend) -> None:
    empty = SnapshotGraph(RepoId.from_full_name("o/r"), 3, (), full_log("o/r", 3), ())

    StorageSnapshotGraphStore(backend, "P1").save(empty)

    assert _rows(backend) == (0, 3, 0)
