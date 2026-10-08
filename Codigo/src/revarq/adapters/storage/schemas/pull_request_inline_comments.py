"""Schema de ``comentarios_inline_Pn`` (protocolo 7.5): um comentário inline por linha."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.shared import FLAG, INTEGER, REPO_ID, TEXT, UTC_DATETIME
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.account import AccountKind
from revarq.domain.models.inline_comment_record import InlineCommentRecord

__all__ = ["INLINE_COMMENTS_SCHEMA"]

INLINE_COMMENTS_SCHEMA: Final = Schema(
    name="comentarios_inline",
    folder="dados",
    record_type=InlineCommentRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("pr_id", "pr_id", INTEGER),
        Column("comentario_id", "comment_id", TEXT),
        Column("review_id", "review_id", TEXT, optional=True),
        Column("thread_id", "thread_id", TEXT, optional=True),
        Column("autor_login", "author_login", TEXT),
        Column("autor_tipo", "author_kind", EnumCodec(AccountKind)),
        Column("autor_associacao", "author_association", TEXT, optional=True),
        Column("autor_e_bot", "author_is_bot", FLAG),
        Column("autor_e_autor_pr", "author_is_pr_author", FLAG),
        Column("corpo", "body", TEXT),
        Column("caminho", "path", TEXT),
        Column("linha", "line", INTEGER, optional=True),
        Column("criado_em", "created_at", UTC_DATETIME),
        Column("em_resposta_a", "in_reply_to", TEXT, optional=True),
        Column("desatualizado", "outdated", FLAG),
        Column("resolvido", "resolved", FLAG),
        Column("resolvido_por", "resolved_by", TEXT, optional=True),
    ),
    key=("repo_id", "pr_id", "comentario_id"),
)
