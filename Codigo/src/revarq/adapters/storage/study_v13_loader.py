"""Leitura das tabelas ``_v13`` que alimentam as análises RQ3 e RQ4 do documento v1.3."""

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.study_metrics import (
    MODULE_PAIR_SCHEMA,
    MODULE_TOTAL_SCHEMA,
    RELIABILITY_SCHEMA,
    REPOSITORY_REVIEW_SCHEMA,
    REPOSITORY_WINDOW_SCHEMA,
)
from revarq.domain.models.study_v13_input import StudyV13Input

__all__ = ["StudyV13Loader"]


class StudyV13Loader:
    """Implementa ``StudyV13Source`` sobre os arquivos ``<schema>_<sufixo>`` do backend."""

    def __init__(self, backend: StorageBackend, suffix: str) -> None:
        self._backend = backend
        self._suffix = suffix

    def load(self) -> StudyV13Input:
        return StudyV13Input(
            module_pairs=tuple(self._read(MODULE_PAIR_SCHEMA)),
            repository_windows=tuple(self._read(REPOSITORY_WINDOW_SCHEMA)),
            reliability=tuple(self._read(RELIABILITY_SCHEMA)),
            repositories=tuple(self._read(REPOSITORY_REVIEW_SCHEMA)),
            module_totals=tuple(self._read(MODULE_TOTAL_SCHEMA)),
        )

    def _read[R](self, schema: Schema[R]) -> list[R]:
        return self._backend.reader(schema, self._suffix).read_all()
