from revarq.adapters.storage.schemas.snapshot_edges import (
    SNAPSHOT_EDGES_SCHEMA,
    SNAPSHOT_MODULES_SCHEMA,
    UNRESOLVED_IMPORTS_SCHEMA,
)
from revarq.domain.models.snapshot_edge_record import SnapshotEdgeKind
from tests.fakes.snapshot_edge_builders import edge_row, log_row, module_count_row


def test_the_edges_table_header_name_and_key() -> None:
    assert SNAPSHOT_EDGES_SCHEMA.header == (
        "repo_id",
        "janela",
        "arquivo_origem",
        "arquivo_destino",
        "modulo_origem",
        "modulo_destino",
        "tipo",
        "extrator",
    )
    assert SNAPSHOT_EDGES_SCHEMA.key == ("repo_id", "janela", "arquivo_origem", "arquivo_destino")
    assert (SNAPSHOT_EDGES_SCHEMA.name, SNAPSHOT_EDGES_SCHEMA.folder) == (
        "arestas_snapshot",
        "dados",
    )


def test_the_unresolved_table_header_name_and_key() -> None:
    assert UNRESOLVED_IMPORTS_SCHEMA.header == (
        "repo_id",
        "janela",
        "tipo",
        "quantidade",
        "exemplos",
    )
    assert UNRESOLVED_IMPORTS_SCHEMA.key == ("repo_id", "janela", "tipo")
    assert UNRESOLVED_IMPORTS_SCHEMA.name == "nao_resolvidos"


def test_the_snapshot_modules_table_header_name_and_key() -> None:
    assert SNAPSHOT_MODULES_SCHEMA.header == ("repo_id", "janela", "modulo", "n_arquivos")
    assert SNAPSHOT_MODULES_SCHEMA.key == ("repo_id", "janela", "modulo")
    assert SNAPSHOT_MODULES_SCHEMA.name == "snapshot_modulos"


def test_an_edge_round_trips_and_writes_the_kind_as_text() -> None:
    record = edge_row()

    cells = SNAPSHOT_EDGES_SCHEMA.encode(record)

    assert cells["tipo"] == "entre"
    assert SNAPSHOT_EDGES_SCHEMA.decode(cells) == record


def test_an_ignored_edge_has_an_empty_module_cell() -> None:
    record = edge_row(source_module=None, kind=SnapshotEdgeKind.IGNORED)

    cells = SNAPSHOT_EDGES_SCHEMA.encode(record)

    assert cells["modulo_origem"] == ""
    assert SNAPSHOT_EDGES_SCHEMA.decode(cells) == record


def test_a_log_row_round_trips_with_examples_that_hold_separators() -> None:
    record = log_row(count=3, examples=("a;b", 'q"uote', "#x, y"))

    cells = UNRESOLVED_IMPORTS_SCHEMA.encode(record)

    assert cells["tipo"] == "workspace"
    assert UNRESOLVED_IMPORTS_SCHEMA.decode(cells) == record


def test_a_log_row_without_examples_round_trips() -> None:
    record = log_row()

    assert UNRESOLVED_IMPORTS_SCHEMA.decode(UNRESOLVED_IMPORTS_SCHEMA.encode(record)) == record


def test_a_module_count_round_trips() -> None:
    record = module_count_row(file_count=0)

    assert SNAPSHOT_MODULES_SCHEMA.decode(SNAPSHOT_MODULES_SCHEMA.encode(record)) == record
