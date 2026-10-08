"""Schema de ``pr_arquivos_Pn`` (protocolo 7.3): um arquivo alterado por PR."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.shared import FLAG, INTEGER, REPO_ID, TEXT
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.file_status import FileStatus
from revarq.domain.models.pull_request_file_record import PullRequestFileRecord
from revarq.domain.rules.file_classification import ExclusionReason

__all__ = ["PULL_REQUEST_FILES_SCHEMA"]

PULL_REQUEST_FILES_SCHEMA: Final = Schema(
    name="pr_arquivos",
    folder="dados",
    record_type=PullRequestFileRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("pr_id", "pr_id", INTEGER),
        Column("caminho", "path", TEXT),
        Column("status", "status", EnumCodec(FileStatus), optional=True),
        Column("caminho_anterior", "previous_path", TEXT, optional=True),
        Column("linhas_adicionadas", "additions", INTEGER),
        Column("linhas_removidas", "deletions", INTEGER),
        Column("e_producao", "is_production", FLAG),
        Column("modulo", "module", TEXT, optional=True),
        Column("motivo_exclusao", "exclusion_reason", EnumCodec(ExclusionReason), optional=True),
    ),
    key=("repo_id", "pr_id", "caminho"),
)
