"""Schema de ``pr_arestas_Pn`` (protocolo 7.9): respostas de acoplamento por PR."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.shared import (
    FLAG,
    INTEGER,
    RATIO,
    REPO_ID,
    TEXT,
    TEXT_LIST,
)
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.models.pr_edge_status import PrEdgeStatus

__all__ = ["PR_EDGES_SCHEMA"]

PR_EDGES_SCHEMA: Final = Schema(
    name="pr_arestas",
    folder="dados",
    record_type=PullRequestEdgeRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("pr_id", "pr_id", INTEGER),
        Column("status", "status", EnumCodec(PrEdgeStatus)),
        Column("motivo", "reason", TEXT, optional=True),
        Column("churn_total", "churn_total", INTEGER, optional=True),
        Column("churn_entre", "churn_between", INTEGER, optional=True),
        Column("churn_intra", "churn_within", INTEGER, optional=True),
        Column("delta_fronteira", "boundary_delta", INTEGER, optional=True),
        Column("churn_total_por_arquivo", "churn_total_per_file", RATIO, optional=True),
        Column("churn_entre_por_arquivo", "churn_between_per_file", RATIO, optional=True),
        Column("churn_intra_por_arquivo", "churn_within_per_file", RATIO, optional=True),
        Column("delta_fronteira_por_arquivo", "boundary_delta_per_file", RATIO, optional=True),
        Column("n_arquivos_producao", "production_files", INTEGER),
        Column("modulos_tocados", "touched_modules", TEXT_LIST),
        Column("cria_ou_remove_modulo", "creates_or_removes_module", FLAG, optional=True),
        Column("pr_grande", "large", FLAG),
        Column("nao_resolvidos", "unresolved", INTEGER, optional=True),
        Column("tempo_ms", "elapsed_ms", INTEGER),
    ),
    key=("repo_id", "pr_id"),
)
