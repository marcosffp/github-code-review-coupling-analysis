"""Schema de ``delta_pr_Pn.csv`` (seção 3.7)."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.shared import INTEGER, RATIO, REPO_ID, SHA
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.calculation_status import CalculationStatus
from revarq.domain.models.delta_record import DeltaRecord

__all__ = ["DELTAS_SCHEMA"]

DELTAS_SCHEMA: Final = Schema(
    name="delta_pr",
    folder="dados",
    record_type=DeltaRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("pr_id", "pr_id", INTEGER),
        Column("sha_pre", "sha_pre", SHA),
        Column("sha_pos", "sha_pos", SHA),
        Column("asi_pre", "asi_pre", RATIO, optional=True),
        Column("asi_pos", "asi_pos", RATIO, optional=True),
        Column("delta_i", "delta_i", RATIO, optional=True),
        Column("delta_relativo", "delta_relative", RATIO, optional=True),
        Column("status_calculo", "status", EnumCodec(CalculationStatus)),
    ),
    key=("repo_id", "pr_id"),
)
