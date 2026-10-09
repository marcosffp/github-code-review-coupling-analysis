"""Schema de ``dados/candidatos_lista_<data>.csv``: a lista de candidatos de uma data."""

from typing import Final

from revarq.adapters.storage.codecs.language_codec import LanguageCodec
from revarq.adapters.storage.codecs.shared import REPO_ID
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.candidate_list_entry import CandidateListEntry

__all__ = ["CANDIDATE_LIST_SCHEMA"]

CANDIDATE_LIST_SCHEMA: Final = Schema(
    name="candidatos_lista",
    folder="dados",
    record_type=CandidateListEntry,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("linguagem", "language", LanguageCodec()),
    ),
    key=("repo_id",),
)
