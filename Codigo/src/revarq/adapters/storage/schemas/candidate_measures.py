"""Schema de ``dados/candidatos_medidas.csv``: medidas brutas do funil, reusadas entre execuções."""

from typing import Final

from revarq.adapters.storage.codecs.shared import HOURS, INTEGER, REPO_ID, TEXT
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.measures_record import MeasuresRecord

__all__ = ["CANDIDATE_MEASURES_SCHEMA"]

CANDIDATE_MEASURES_SCHEMA: Final = Schema(
    name="candidatos_medidas",
    folder="dados",
    record_type=MeasuresRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("chave_validade", "cache_key", TEXT),
        Column("n_prs_janela", "window_prs", INTEGER, optional=True),
        Column("n_prs_medidos", "merged_prs", INTEGER, optional=True),
        Column("n_prs_autor_humano", "human_authored_prs", INTEGER, optional=True),
        Column("n_prs_revisados", "human_reviewed_prs", INTEGER, optional=True),
        Column("n_prs_bot", "bot_prs", INTEGER, optional=True),
        Column("n_prs_com_comentario_inline", "inline_commented_prs", INTEGER, optional=True),
        Column("n_prs_merge_commit", "merge_count", INTEGER, optional=True),
        Column("n_prs_squash", "squash_count", INTEGER, optional=True),
        Column("n_prs_metodo_desconhecido", "unknown_count", INTEGER, optional=True),
        Column("mediana_revisados_por_janela", "median_reviewed_per_window", HOURS, optional=True),
        Column("n_janelas_abaixo_do_minimo", "low_windows", INTEGER, optional=True),
        Column("n_janelas", "window_count", INTEGER, optional=True),
        Column("n_commits", "commits_total", INTEGER, optional=True),
        Column("n_commits_sem_pr", "commits_without_pr", INTEGER, optional=True),
    ),
    key=("repo_id",),
)
