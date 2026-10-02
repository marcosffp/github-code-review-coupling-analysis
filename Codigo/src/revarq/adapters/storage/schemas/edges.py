"""Schema de ``arestas_Pn.csv`` (seção 3.5)."""

from typing import Final

from revarq.adapters.storage.codecs.shared import REPO_ID, SHA, TEXT
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.edge_record import EdgeRecord

__all__ = ["EDGES_SCHEMA"]

EDGES_SCHEMA: Final = Schema(
    name="arestas",
    folder="dados",
    record_type=EdgeRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("commit_sha", "commit_sha", SHA),
        Column("arquivo_origem", "source_file", TEXT),
        Column("arquivo_destino", "target_file", TEXT),
        Column("extrator", "extractor", TEXT),
    ),
    key=("repo_id", "commit_sha", "arquivo_origem", "arquivo_destino"),
)
