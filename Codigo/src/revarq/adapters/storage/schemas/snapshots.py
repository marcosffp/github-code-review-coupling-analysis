"""Schema de ``snapshots_Pn.csv`` (protocolo 7.8)."""

from typing import Final

from revarq.adapters.storage.codecs.shared import INTEGER, REPO_ID, SHA, TEXT, UTC_DATETIME
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.snapshot_record import SnapshotRecord

__all__ = ["SNAPSHOTS_SCHEMA"]

SNAPSHOTS_SCHEMA: Final = Schema(
    name="snapshots",
    folder="dados",
    record_type=SnapshotRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("janela", "window", INTEGER),
        Column("data_fim", "window_end", UTC_DATETIME),
        Column("sha", "sha", SHA, optional=True),
        Column("data_commit", "committed_at", UTC_DATETIME, optional=True),
        Column("motivo", "reason", TEXT, optional=True),
    ),
    key=("repo_id", "janela"),
)
