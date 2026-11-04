"""Schemas de ``dados/candidatos_decisao.csv`` e ``dados/candidatos_avaliacao.csv`` (funil v1.3)."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.language_codec import LanguageCodec
from revarq.adapters.storage.codecs.shared import INTEGER, REPO_ID, TEXT, UTC_DATETIME
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.run_stamp_columns import RUN_STAMP_COLUMNS
from revarq.domain.funnel.records import (
    CriterionEvaluationRecord,
    FunnelDecisionRecord,
    RawEvidenceRecord,
)
from revarq.domain.funnel.states import CriterionState, Decision, Rq

__all__ = [
    "CANDIDATE_DECISION_SCHEMA",
    "CANDIDATE_EVALUATION_SCHEMA",
    "RAW_EVIDENCE_SCHEMA",
]

_DECISION = EnumCodec(Decision)

CANDIDATE_DECISION_SCHEMA: Final = Schema(
    name="candidatos_decisao",
    folder="dados",
    record_type=FunnelDecisionRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("linguagem", "language", LanguageCodec()),
        Column("posicao_ordem", "position", INTEGER),
        Column("decisao_rq1", "rq1", _DECISION),
        Column("decisao_rq2", "rq2", _DECISION),
        Column("decisao_rq3", "rq3", _DECISION),
        Column("decisao_rq4", "rq4", _DECISION),
        Column("criterio_reprovado_rq1", "failed_criterion", TEXT, optional=True),
        Column("tentativas", "attempts", INTEGER),
        Column("id_repositorio", "database_id", INTEGER, optional=True),
        Column("versao_criterio", "criterion_version", TEXT),
        *RUN_STAMP_COLUMNS,
    ),
    key=("repo_id", "versao_criterio"),
)

CANDIDATE_EVALUATION_SCHEMA: Final = Schema(
    name="candidatos_avaliacao",
    folder="dados",
    record_type=CriterionEvaluationRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("rq", "rq", EnumCodec(Rq)),
        Column("criterio", "criterion", TEXT),
        Column("estado", "state", EnumCodec(CriterionState)),
        Column("detalhe", "detail", TEXT),
        Column("valor", "value", TEXT, optional=True),
        Column("limiar", "threshold", TEXT, optional=True),
        Column("versao_criterio", "criterion_version", TEXT),
        *RUN_STAMP_COLUMNS,
    ),
    key=("repo_id", "rq", "criterio", "versao_criterio"),
)

RAW_EVIDENCE_SCHEMA: Final = Schema(
    name="evidencia_bruta",
    folder="dados",
    record_type=RawEvidenceRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("recurso", "resource", TEXT),
        Column("escopo", "scope", TEXT),
        Column("hash_requisicao", "request_hash", TEXT),
        Column("formato", "format", TEXT),
        Column("observado_em", "observed_at", UTC_DATETIME),
        Column("conteudo", "payload", TEXT),
        *RUN_STAMP_COLUMNS,
    ),
    key=("repo_id", "recurso", "escopo", "hash_requisicao", "formato"),
)
