"""Schema de ``dados/candidatos_funil.csv``: as contagens do funil de cada candidato avaliado."""

from typing import Final

from revarq.adapters.storage.codecs.language_codec import LanguageCodec
from revarq.adapters.storage.codecs.shared import HOURS, INTEGER, REPO_ID
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.funnel_record import FunnelRecord

__all__ = ["CANDIDATE_FUNNEL_SCHEMA"]

CANDIDATE_FUNNEL_SCHEMA: Final = Schema(
    name="candidatos_funil",
    folder="dados",
    record_type=FunnelRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("linguagem", "language", LanguageCodec()),
        Column("n_prs_janela", "window_prs", INTEGER, optional=True),
        Column("n_prs_medidos", "merged_prs", INTEGER, optional=True),
        Column("n_prs_autor_humano", "human_authored_prs", INTEGER, optional=True),
        Column("n_prs_revisados", "human_reviewed_prs", INTEGER, optional=True),
        Column("n_prs_bot", "bot_prs", INTEGER, optional=True),
        Column("n_commits", "commits_total", INTEGER, optional=True),
        Column("n_commits_sem_pr", "commits_without_pr", INTEGER, optional=True),
        Column("n_prs_com_comentario_inline", "inline_commented_prs", INTEGER, optional=True),
        Column("n_prs_merge_commit", "merge_count", INTEGER, optional=True),
        Column("n_prs_squash", "squash_count", INTEGER, optional=True),
        Column("n_prs_metodo_desconhecido", "unknown_count", INTEGER, optional=True),
        Column("mediana_revisados_por_janela", "median_reviewed_per_window", HOURS, optional=True),
        Column("n_janelas_abaixo_do_minimo", "low_windows", INTEGER, optional=True),
        Column("n_janelas", "window_count", INTEGER, optional=True),
    ),
    key=("repo_id",),
)
