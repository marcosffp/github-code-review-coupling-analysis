"""Leitura dos arquivos consolidados que alimentam as análises."""

from typing import Final, Protocol

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.pull_request_metrics import PULL_REQUEST_METRICS_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.schemas.release_metrics import RELEASE_METRICS_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.domain.errors import ContractViolation
from revarq.domain.models.analysis_input import AnalysisInput
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_status import RepositoryStatus

__all__ = ["AnalysisLoader"]

_COMPUTE_METRICS_FIRST: Final = "run revarq-compute-metrics first"


class _HasRepoId(Protocol):
    @property
    def repo_id(self) -> RepoId: ...


class AnalysisLoader:
    """Implementa ``AnalysisSource`` sobre os arquivos ``<schema>_<sufixo>`` do backend.

    Lê ``metricas_pr``, ``metricas_release``, ``pr_dados`` e ``repos``. A linguagem de cada
    repositório vem de ``repos``, só dos titulares; os registros dos demais ficam de fora.
    """

    def __init__(self, backend: StorageBackend, suffix: str) -> None:
        self._backend = backend
        self._suffix = suffix

    def load(self) -> AnalysisInput:
        """Lê os quatro arquivos; um ausente ou vazio é ``ContractViolation``."""
        language_of = self._languages()
        return AnalysisInput(
            language_of=language_of,
            pr_metrics=self._starters_only(PULL_REQUEST_METRICS_SCHEMA, language_of),
            release_metrics=self._starters_only(RELEASE_METRICS_SCHEMA, language_of),
            pull_requests=self._starters_only(PULL_REQUESTS_SCHEMA, language_of),
        )

    def _languages(self) -> dict[RepoId, Language]:
        return {
            record.repo_id: record.language
            for record in self._read(REPOS_SCHEMA)
            if record.status is RepositoryStatus.STARTER
        }

    def _starters_only[R: _HasRepoId](
        self, schema: Schema[R], language_of: dict[RepoId, Language]
    ) -> tuple[R, ...]:
        return tuple(record for record in self._read(schema) if record.repo_id in language_of)

    def _read[R](self, schema: Schema[R]) -> list[R]:
        records = self._backend.reader(schema, self._suffix).read_all()
        if not records:
            raise ContractViolation(_COMPUTE_METRICS_FIRST)
        return records
