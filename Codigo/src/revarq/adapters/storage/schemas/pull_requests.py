"""Schema de ``pr_dados_Pn.csv`` (seção 3.4)."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.shared import (
    FLAG,
    HOURS,
    INTEGER,
    REPO_ID,
    SHA,
    TEXT,
    TEXT_LIST,
    UTC_DATETIME,
    WINDOW_INDEX,
)
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.member import Member
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.pull_request_type import PullRequestType

__all__ = ["PULL_REQUESTS_SCHEMA"]

PULL_REQUESTS_SCHEMA: Final = Schema(
    name="pr_dados",
    folder="dados",
    record_type=PullRequestRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("pr_id", "pr_id", INTEGER),
        Column("integrante", "member", EnumCodec(Member)),
        Column("janela", "window", WINDOW_INDEX),
        Column("created_at", "created_at", UTC_DATETIME),
        Column("merged_at", "merged_at", UTC_DATETIME),
        Column("merge_commit_sha", "merge_commit_sha", SHA),
        Column("parent_sha", "parent_sha", SHA),
        Column("autor_login", "author_login", TEXT),
        Column("autor_e_bot", "author_is_bot", FLAG),
        Column("autor_e_agente_ia", "author_is_ai_agent", FLAG),
        Column("n_revisores", "reviewer_count", INTEGER),
        Column("teve_revisao_humana", "had_human_review", FLAG),
        Column("n_comentarios", "comment_count", INTEGER),
        Column("n_iteracoes", "iteration_count", INTEGER),
        Column("tempo_merge_h", "merge_time_hours", HOURS),
        Column("arquivos_alterados", "changed_files", INTEGER),
        Column("n_arquivos_producao", "production_files", INTEGER),
        Column("arquivos_discutidos", "discussed_files", INTEGER),
        Column("linhas_alteradas", "changed_lines", INTEGER),
        Column("tipo_pr", "pr_type", EnumCodec(PullRequestType)),
        Column("modulos_tocados", "touched_modules", TEXT_LIST),
        Column("n_modulos_tocados", "touched_module_count", INTEGER),
        Column("total_modulos", "total_modules", INTEGER),
        Column("amostra_delta", "in_delta_sample", FLAG),
    ),
    key=("repo_id", "pr_id"),
)
