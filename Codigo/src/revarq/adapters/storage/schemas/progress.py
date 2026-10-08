"""Schema do checkpoint ``logs/progresso_Pn.csv``."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.shared import TEXT, UTC_DATETIME
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus

__all__ = ["PROGRESS_SCHEMA"]

PROGRESS_SCHEMA: Final = Schema(
    name="progresso",
    folder="logs",
    record_type=ProgressRecord,
    columns=(
        Column("etapa", "stage", TEXT),
        Column("unidade", "unit", TEXT),
        Column("status", "status", EnumCodec(ProgressStatus)),
        Column("atualizado_em", "updated_at", UTC_DATETIME),
        Column("motivo", "reason", TEXT, optional=True),
    ),
    key=("etapa", "unidade"),
    journal=True,
)
