"""Schema de ``dados/funil_evento.csv``: uma linha por candidato, etapa e tentativa (v1.3, 8.3)."""

from typing import Final

from revarq.adapters.storage.codecs.language_codec import LanguageCodec
from revarq.adapters.storage.codecs.shared import HOURS, INTEGER, REPO_ID, TEXT, UTC_DATETIME
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.run_stamp_columns import RUN_STAMP_COLUMNS_WITHOUT_RUN_ID
from revarq.domain.funnel.events import FunnelEventRecord

__all__ = ["FUNNEL_EVENT_SCHEMA"]

FUNNEL_EVENT_SCHEMA: Final = Schema(
    name="funil_evento",
    folder="dados",
    record_type=FunnelEventRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("linguagem", "language", LanguageCodec()),
        Column("etapa", "stage", TEXT),
        Column("rodada", "round", INTEGER),
        Column("tentativa", "attempt", INTEGER),
        Column("resultado", "result", TEXT),
        Column("motivo", "reason", TEXT),
        Column("valor_observado", "value", TEXT, optional=True),
        Column("limiar", "threshold", TEXT, optional=True),
        Column("versao_criterio", "criterion_version", TEXT),
        Column("t_inicio", "started_at", UTC_DATETIME),
        Column("t_fim", "finished_at", UTC_DATETIME),
        Column("espera_ratelimit_s", "rate_limit_wait_seconds", HOURS),
        Column("req_graphql", "graphql_requests", INTEGER),
        Column("req_rest", "rest_requests", INTEGER),
        Column("req_search", "search_requests", INTEGER),
        Column("cpu_s", "cpu_seconds", HOURS),
        Column("run_id", "run_id", TEXT),
        *RUN_STAMP_COLUMNS_WITHOUT_RUN_ID,
    ),
    key=("repo_id", "etapa", "tentativa"),
)
