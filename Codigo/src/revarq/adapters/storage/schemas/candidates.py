"""Schema do arquivo interno ``dados/selecao_candidatos.csv`` (etapa 1)."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.shared import FLAG, INTEGER, RATIO, REPO_ID, TEXT
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.candidate_record import CandidateRecord
from revarq.domain.models.language import Language

__all__ = ["CANDIDATES_SCHEMA"]

CANDIDATES_SCHEMA: Final = Schema(
    name="selecao_candidatos",
    folder="dados",
    record_type=CandidateRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("linguagem", "language", EnumCodec(Language)),
        Column("aceito", "accepted", FLAG),
        Column("criterio_reprovado", "failed_criterion", TEXT, optional=True),
        Column("n_releases_estaveis", "stable_release_count", INTEGER, optional=True),
        Column("n_prs_merged_total", "merged_pr_total", INTEGER, optional=True),
        Column("pct_prs_com_revisao", "reviewed_pr_ratio", RATIO, optional=True),
        Column("pct_prs_bot", "bot_pr_ratio", RATIO, optional=True),
    ),
    key=("repo_id",),
)
