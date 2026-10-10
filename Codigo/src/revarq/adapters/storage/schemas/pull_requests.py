"""Schema de ``pr_dados_Pn.csv`` (seção 3.4)."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.member_codec import MemberCodec
from revarq.adapters.storage.codecs.shared import (
    FLAG,
    HOURS,
    INTEGER,
    JSON_TEXT_LIST,
    REPO_ID,
    SHA,
    SHA_LIST,
    TEXT,
    TEXT_LIST,
    UTC_DATETIME,
    WINDOW_INDEX,
)
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.rules.merge_method import MergeMethod

__all__ = ["PULL_REQUESTS_SCHEMA"]

PULL_REQUESTS_SCHEMA: Final = Schema(
    name="pr_dados",
    folder="dados",
    record_type=PullRequestRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("pr_id", "pr_id", INTEGER),
        Column("integrante", "member", MemberCodec()),
        Column("janela", "window", WINDOW_INDEX, optional=True),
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
        Column("titulo", "title", TEXT),
        Column("rotulos", "labels", JSON_TEXT_LIST),
        Column("autor_associacao", "author_association", TEXT, optional=True),
        Column("pronto_para_revisao_em", "ready_for_review_at", UTC_DATETIME, optional=True),
        Column("primeira_revisao_em", "first_review_at", UTC_DATETIME, optional=True),
        Column("mesclado_por", "merged_by", TEXT, optional=True),
        Column("pais_do_merge", "merge_parents", SHA_LIST),
        Column("metodo_de_merge", "merge_method", EnumCodec(MergeMethod)),
        Column("numero_no_assunto_do_merge", "merge_subject_pr_number", INTEGER, optional=True),
        Column("base_ref", "base_ref", TEXT),
        Column("adicoes", "additions", INTEGER, optional=True),
        Column("delecoes", "deletions", INTEGER, optional=True),
        Column("arquivos_alterados_total", "total_changed_files", INTEGER, optional=True),
        Column("n_commits", "commit_count", INTEGER, optional=True),
        Column("truncado", "truncated", FLAG),
        Column("em_pilha", "stacked", FLAG),
        Column("pr_grande", "large", FLAG),
        Column("cria_ou_remove_modulo", "creates_or_removes_module", FLAG, optional=True),
        Column("janela_fixa", "fixed_window", INTEGER, optional=True),
    ),
    key=("repo_id", "pr_id"),
)
