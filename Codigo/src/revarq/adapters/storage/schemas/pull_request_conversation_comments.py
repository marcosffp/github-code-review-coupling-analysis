"""Schema de ``comentarios_conversa_Pn`` (protocolo 7.6): um comentário da conversa por linha."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.shared import FLAG, INTEGER, REPO_ID, TEXT, UTC_DATETIME
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.account import AccountKind
from revarq.domain.models.conversation_comment_record import ConversationCommentRecord

__all__ = ["CONVERSATION_COMMENTS_SCHEMA"]

CONVERSATION_COMMENTS_SCHEMA: Final = Schema(
    name="comentarios_conversa",
    folder="dados",
    record_type=ConversationCommentRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("pr_id", "pr_id", INTEGER),
        Column("comentario_id", "comment_id", TEXT),
        Column("autor_login", "author_login", TEXT),
        Column("autor_tipo", "author_kind", EnumCodec(AccountKind)),
        Column("autor_associacao", "author_association", TEXT, optional=True),
        Column("autor_e_bot", "author_is_bot", FLAG),
        Column("autor_e_autor_pr", "author_is_pr_author", FLAG),
        Column("corpo", "body", TEXT),
        Column("criado_em", "created_at", UTC_DATETIME),
    ),
    key=("repo_id", "pr_id", "comentario_id"),
)
