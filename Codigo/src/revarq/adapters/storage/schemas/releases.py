"""Schema de ``releases_Pn.csv`` (seção 3.3)."""

from typing import Final

from revarq.adapters.storage.codecs.shared import RELEASE_INDEX, REPO_ID, SHA, TEXT, UTC_DATETIME
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.release_record import ReleaseRecord

__all__ = ["RELEASES_SCHEMA"]

RELEASES_SCHEMA: Final = Schema(
    name="releases",
    folder="dados",
    record_type=ReleaseRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("release_idx", "release_index", RELEASE_INDEX),
        Column("tag", "tag", TEXT),
        Column("commit_sha", "commit_sha", SHA),
        Column("release_date", "release_date", UTC_DATETIME),
    ),
    key=("repo_id", "release_idx"),
)
