"""Schema de ``reviews_Pn`` (protocolo 7.4): um review por linha, com o corpo inteiro."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.shared import (
    FLAG,
    INTEGER,
    REPO_ID,
    SHA,
    TEXT,
    UTC_DATETIME,
)
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.account import AccountKind
from revarq.domain.models.review_record import ReviewRecord
from revarq.domain.models.review_state import ReviewState

__all__ = ["REVIEWS_SCHEMA"]

REVIEWS_SCHEMA: Final = Schema(
    name="reviews",
    folder="dados",
    record_type=ReviewRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("pr_id", "pr_id", INTEGER),
        Column("review_id", "review_id", TEXT),
        Column("autor_login", "author_login", TEXT),
        Column("autor_tipo", "author_kind", EnumCodec(AccountKind)),
        Column("autor_associacao", "author_association", TEXT, optional=True),
        Column("autor_e_bot", "author_is_bot", FLAG),
        Column("autor_e_autor_pr", "author_is_pr_author", FLAG),
        Column("estado", "state", EnumCodec(ReviewState), optional=True),
        Column("corpo", "body", TEXT),
        Column("enviado_em", "submitted_at", UTC_DATETIME),
        Column("commit_id", "commit_sha", SHA, optional=True),
    ),
    key=("repo_id", "pr_id", "review_id"),
)
