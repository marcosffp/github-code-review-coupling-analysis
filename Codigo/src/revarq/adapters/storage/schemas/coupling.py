"""Schema de ``acoplamento_Pn.csv`` (seção 3.6)."""

from typing import Final

from revarq.adapters.storage.codecs.shared import INTEGER, RATIO, RELEASE_INDEX, REPO_ID, SHA, TEXT
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.coupling_record import CouplingRecord

__all__ = ["COUPLING_SCHEMA"]

COUPLING_SCHEMA: Final = Schema(
    name="acoplamento",
    folder="dados",
    record_type=CouplingRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("release_idx", "release_index", RELEASE_INDEX),
        Column("commit_sha", "commit_sha", SHA),
        Column("modulo", "module", TEXT),
        Column("ca", "afferent", INTEGER),
        Column("ce", "efferent", INTEGER),
        Column("i", "instability", RATIO, optional=True),
        Column("extrator", "extractor", TEXT),
    ),
    key=("repo_id", "release_idx", "modulo"),
)
