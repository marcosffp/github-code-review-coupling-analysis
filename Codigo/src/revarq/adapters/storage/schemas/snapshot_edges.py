"""Schemas das tabelas do grafo por snapshot (protocolo 7.8): arestas, não resolvidos, módulos."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.shared import INTEGER, JSON_TEXT_LIST, REPO_ID, TEXT
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.import_edges import UnresolvedKind
from revarq.domain.models.snapshot_coverage_record import SnapshotCoverageRecord
from revarq.domain.models.snapshot_edge_record import SnapshotEdgeKind, SnapshotEdgeRecord
from revarq.domain.models.snapshot_module_record import SnapshotModuleRecord
from revarq.domain.models.unresolved_import_record import UnresolvedImportRecord

__all__ = [
    "SNAPSHOT_COVERAGE_SCHEMA",
    "SNAPSHOT_EDGES_SCHEMA",
    "SNAPSHOT_MODULES_SCHEMA",
    "UNRESOLVED_IMPORTS_SCHEMA",
]

SNAPSHOT_EDGES_SCHEMA: Final = Schema(
    name="arestas_snapshot",
    folder="dados",
    record_type=SnapshotEdgeRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("janela", "window", INTEGER),
        Column("arquivo_origem", "source_file", TEXT),
        Column("arquivo_destino", "target_file", TEXT),
        Column("modulo_origem", "source_module", TEXT, optional=True),
        Column("modulo_destino", "target_module", TEXT, optional=True),
        Column("tipo", "kind", EnumCodec(SnapshotEdgeKind)),
        Column("extrator", "extractor", TEXT),
    ),
    key=("repo_id", "janela", "arquivo_origem", "arquivo_destino"),
)

UNRESOLVED_IMPORTS_SCHEMA: Final = Schema(
    name="nao_resolvidos",
    folder="dados",
    record_type=UnresolvedImportRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("janela", "window", INTEGER),
        Column("tipo", "kind", EnumCodec(UnresolvedKind)),
        Column("quantidade", "count", INTEGER),
        Column("exemplos", "examples", JSON_TEXT_LIST),
    ),
    key=("repo_id", "janela", "tipo"),
)

SNAPSHOT_MODULES_SCHEMA: Final = Schema(
    name="snapshot_modulos",
    folder="dados",
    record_type=SnapshotModuleRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("janela", "window", INTEGER),
        Column("modulo", "module", TEXT),
        Column("n_arquivos", "file_count", INTEGER),
    ),
    key=("repo_id", "janela", "modulo"),
)

SNAPSHOT_COVERAGE_SCHEMA: Final = Schema(
    name="snapshot_cobertura",
    folder="dados",
    record_type=SnapshotCoverageRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("janela", "window", INTEGER),
        Column("n_arquivos_producao", "production_files", INTEGER),
        Column("n_nao_lidos", "unparsed_files", INTEGER),
    ),
    key=("repo_id", "janela"),
)
