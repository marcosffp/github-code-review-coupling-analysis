"""Schema de ``dados/candidatos_rejeitados_<integrante>.csv``: o motivo de cada rejeição."""

from typing import Final

from revarq.adapters.storage.codecs.language_codec import LanguageCodec
from revarq.adapters.storage.codecs.shared import INTEGER, REPO_ID, TEXT
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.rejection_record import RejectionRecord

__all__ = ["CANDIDATE_REJECTIONS_SCHEMA"]

CANDIDATE_REJECTIONS_SCHEMA: Final = Schema(
    name="candidatos_rejeitados",
    folder="dados",
    record_type=RejectionRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("linguagem", "language", LanguageCodec()),
        Column("criterio", "criterion", TEXT),
        Column("valor", "value", TEXT, optional=True),
        Column("limiar", "threshold", TEXT, optional=True),
        Column("posicao_percurso", "position", INTEGER),
    ),
    key=("repo_id",),
)
