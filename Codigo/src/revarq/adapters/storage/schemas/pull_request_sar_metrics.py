"""Schema da tabela de métricas de revisão por PR da população principal (protocolo 6.4).

O nome é ``metricas_pr_sar`` porque ``metricas_pr`` é o arquivo legado do piloto, que não muda.
"""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.shared import (
    FLAG,
    HOURS,
    INTEGER,
    PRECISE_RATIO,
    RATIO,
    REPO_ID,
)
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.language import Language
from revarq.domain.models.pull_request_sar_record import PullRequestSarRecord
from revarq.domain.models.pull_request_type import PullRequestType

__all__ = ["PULL_REQUEST_SAR_SCHEMA"]

PULL_REQUEST_SAR_SCHEMA: Final = Schema(
    name="metricas_pr_sar",
    folder="metricas",
    record_type=PullRequestSarRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("pr_id", "pr_id", INTEGER),
        Column("linguagem", "language", EnumCodec(Language)),
        Column("janela_fixa", "fixed_window", INTEGER),
        Column("dr", "review_density", PRECISE_RATIO),
        Column("ti", "iteration_rate", PRECISE_RATIO),
        Column("ar", "relative_coverage", PRECISE_RATIO),
        Column("nr", "reviewer_count", INTEGER),
        Column("n_aprovacoes", "approval_count", INTEGER),
        Column("n_changes_requested", "changes_requested_count", INTEGER),
        Column("horas_ate_primeira_revisao", "hours_to_first_review", HOURS, optional=True),
        Column("n_comentarios_conversa", "conversation_comment_count", INTEGER),
        Column("fracao_comentarios_autor", "author_comment_share", RATIO, optional=True),
        Column("sar", "review_activity_score", PRECISE_RATIO),
        Column("sar_minmax", "sar_minmax", PRECISE_RATIO),
        Column("sar_winsor", "sar_winsor", PRECISE_RATIO),
        Column("sar_residual", "sar_residual", PRECISE_RATIO, optional=True),
        Column("linhas_alteradas", "changed_lines", INTEGER),
        Column("arquivos_alterados", "changed_files", INTEGER),
        Column("n_modulos_tocados", "touched_module_count", INTEGER),
        Column("tipo_pr", "pr_type", EnumCodec(PullRequestType)),
        Column("e_bot", "author_is_bot", FLAG),
        Column("e_agente_ia", "author_is_ai_agent", FLAG),
        Column("teve_revisao_humana", "had_human_review", FLAG),
        Column("cria_ou_remove_modulo", "creates_or_removes_module", FLAG, optional=True),
        Column("pr_grande", "large", FLAG),
    ),
    key=("repo_id", "pr_id"),
)
