"""Schemas de ``dados/candidatos_decisao.csv`` e ``dados/candidatos_avaliacao.csv`` (funil v1.3)."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.language_codec import LanguageCodec
from revarq.adapters.storage.codecs.shared import INTEGER, REPO_ID, TEXT
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.funnel.records import CriterionEvaluationRecord, FunnelDecisionRecord
from revarq.domain.funnel.states import CriterionState, Decision, Rq

__all__ = ["CANDIDATE_DECISION_SCHEMA", "CANDIDATE_EVALUATION_SCHEMA"]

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
    ),
    key=("repo_id",),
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
    ),
    key=("repo_id", "rq", "criterio"),
)
