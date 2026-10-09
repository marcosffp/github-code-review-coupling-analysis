"""Schema de ``repos_Pn.csv`` (seção 3.2)."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.language_codec import LanguageCodec
from revarq.adapters.storage.codecs.member_codec import MemberCodec
from revarq.adapters.storage.codecs.shared import INTEGER, RATIO, REPO_ID, TEXT_LIST
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus

__all__ = ["REPOS_SCHEMA"]

REPOS_SCHEMA: Final = Schema(
    name="repos",
    folder="dados",
    record_type=RepositoryRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("integrante", "member", MemberCodec()),
        Column("linguagem", "language", LanguageCodec()),
        Column("n_releases_estaveis", "stable_release_count", INTEGER, optional=True),
        Column("n_prs_merged_total", "merged_pr_total", INTEGER, optional=True),
        Column("pct_prs_com_revisao", "reviewed_pr_ratio", RATIO, optional=True),
        Column("pct_prs_bot", "bot_pr_ratio", RATIO, optional=True),
        Column("n_modulos", "module_count", INTEGER, optional=True),
        Column("status", "status", EnumCodec(RepositoryStatus)),
        Column("criterio_reprovado", "failed_criteria", TEXT_LIST),
        Column("posicao_sorteio", "draw_position", INTEGER, optional=True),
    ),
    key=("repo_id",),
)
