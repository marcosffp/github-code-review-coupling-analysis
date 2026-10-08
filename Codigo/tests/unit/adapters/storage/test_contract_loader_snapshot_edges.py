from pathlib import Path

from revarq.adapters.storage.contract_loader import CsvContractLoader
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schemas.snapshot_edges import (
    SNAPSHOT_EDGES_SCHEMA,
    SNAPSHOT_MODULES_SCHEMA,
    UNRESOLVED_IMPORTS_SCHEMA,
)
from revarq.domain.models.member import Member
from tests.fakes.snapshot_edge_builders import edge_row, full_log, module_count_row


def _loader(tmp_path: Path) -> tuple[CsvStorageBackend, CsvContractLoader]:
    backend = CsvStorageBackend(tmp_path)
    return backend, CsvContractLoader(backend)


def test_the_snapshot_graph_tables_are_loaded_into_the_dataset(tmp_path: Path) -> None:
    backend, loader = _loader(tmp_path)
    edges = (edge_row(),)
    log = full_log(workspace=1)
    modules = (module_count_row(),)
    backend.writer(SNAPSHOT_EDGES_SCHEMA, "P1").overwrite(edges)
    backend.writer(UNRESOLVED_IMPORTS_SCHEMA, "P1").overwrite(log)
    backend.writer(SNAPSHOT_MODULES_SCHEMA, "P1").overwrite(modules)

    loaded = loader.load(Member.P1, frozenset())

    assert loaded.violations == ()
    assert loaded.dataset.snapshot_edges == edges
    assert sorted(loaded.dataset.unresolved_imports, key=repr) == sorted(log, key=repr)
    assert loaded.dataset.snapshot_modules == modules


def test_missing_snapshot_graph_files_are_empty_tables(tmp_path: Path) -> None:
    _, loader = _loader(tmp_path)

    loaded = loader.load(Member.P1, frozenset())

    assert loaded.violations == ()
    assert loaded.dataset.snapshot_edges == ()
    assert loaded.dataset.unresolved_imports == ()


def test_a_duplicate_edge_is_reported_under_its_file(tmp_path: Path) -> None:
    backend, loader = _loader(tmp_path)
    backend.writer(SNAPSHOT_EDGES_SCHEMA, "P1").overwrite([edge_row()])
    path = backend.path_for(SNAPSHOT_EDGES_SCHEMA, "P1")
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join([*lines, lines[1]]) + "\n", encoding="utf-8")

    loaded = loader.load(Member.P1, frozenset())

    assert [(v.rule, v.file) for v in loaded.violations] == [
        ("duplicate_key", "arestas_snapshot.csv")
    ]


def test_an_edge_whose_kind_contradicts_its_modules_is_a_format_violation(tmp_path: Path) -> None:
    backend, loader = _loader(tmp_path)
    backend.writer(SNAPSHOT_EDGES_SCHEMA, "P1").overwrite([edge_row()])
    path = backend.path_for(SNAPSHOT_EDGES_SCHEMA, "P1")
    path.write_text(
        path.read_text(encoding="utf-8").replace(",entre,", ",intra,"), encoding="utf-8"
    )

    loaded = loader.load(Member.P1, frozenset())

    assert [(v.rule, v.file) for v in loaded.violations] == [("format", "arestas_snapshot.csv")]
    assert loaded.dataset.snapshot_edges == ()
