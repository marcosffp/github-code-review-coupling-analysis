"""Leitura das tabelas que alimentam as análises do protocolo."""

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.module_window_sar_metrics import MODULE_WINDOW_SAR_SCHEMA
from revarq.adapters.storage.schemas.pr_edges import PR_EDGES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_sar_metrics import PULL_REQUEST_SAR_SCHEMA
from revarq.domain.models.study_analysis_input import StudyAnalysisInput

__all__ = ["StudyAnalysisLoader"]


class StudyAnalysisLoader:
    """Implementa ``StudyAnalysisSource`` sobre os arquivos ``<schema>_<sufixo>`` do backend.

    Funciona com qualquer backend (CSV ou SQLite). Lê ``metricas_pr_sar`` e
    ``metricas_modulo_janela`` (gravadas por ``compute-metrics``, só com os titulares) e
    ``pr_arestas`` consolidado; tabela ausente ou vazia vira tupla vazia.
    """

    def __init__(self, backend: StorageBackend, suffix: str) -> None:
        self._backend = backend
        self._suffix = suffix

    def load(self) -> StudyAnalysisInput:
        return StudyAnalysisInput(
            pull_requests=tuple(self._read(PULL_REQUEST_SAR_SCHEMA)),
            pr_edges=tuple(self._read(PR_EDGES_SCHEMA)),
            module_windows=tuple(self._read(MODULE_WINDOW_SAR_SCHEMA)),
        )

    def _read[R](self, schema: Schema[R]) -> list[R]:
        return self._backend.reader(schema, self._suffix).read_all()
