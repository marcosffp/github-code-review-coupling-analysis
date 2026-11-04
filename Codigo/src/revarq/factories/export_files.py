"""Os arquivos da exportação: um por esquema coletado e por sufixo (integrante, etc.)."""

from collections.abc import Sequence
from pathlib import Path
from typing import Any, Final

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.csv.atomic_file_writer import AtomicFileWriter
from revarq.adapters.storage.csv.csv_table_exporter import CsvTableExporter
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.candidate_structure import CANDIDATE_STRUCTURE_SCHEMA
from revarq.adapters.storage.schemas.candidates import CANDIDATES_SCHEMA
from revarq.adapters.storage.schemas.candidates_decision import (
    CANDIDATE_DECISION_SCHEMA,
    CANDIDATE_EVALUATION_SCHEMA,
    RAW_EVIDENCE_SCHEMA,
)
from revarq.adapters.storage.schemas.coupling import COUPLING_SCHEMA
from revarq.adapters.storage.schemas.deltas import DELTAS_SCHEMA
from revarq.adapters.storage.schemas.diff_local import DIFF_LOCAL_SCHEMA
from revarq.adapters.storage.schemas.edges import EDGES_SCHEMA
from revarq.adapters.storage.schemas.funnel_event import FUNNEL_EVENT_SCHEMA
from revarq.adapters.storage.schemas.module_window_sar_metrics import MODULE_WINDOW_SAR_SCHEMA
from revarq.adapters.storage.schemas.module_windows import MODULE_WINDOWS_SCHEMA
from revarq.adapters.storage.schemas.modules import MODULE_SUMMARIES_SCHEMA, MODULES_SCHEMA
from revarq.adapters.storage.schemas.pr_edges import PR_EDGES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_commits import PULL_REQUEST_COMMITS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_conversation_comments import (
    CONVERSATION_COMMENTS_SCHEMA,
)
from revarq.adapters.storage.schemas.pull_request_files import PULL_REQUEST_FILES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_inline_comments import INLINE_COMMENTS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_metrics import PULL_REQUEST_METRICS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_reviews import REVIEWS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_sar_metrics import PULL_REQUEST_SAR_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.schemas.release_metrics import RELEASE_METRICS_SCHEMA
from revarq.adapters.storage.schemas.releases import RELEASES_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.adapters.storage.schemas.snapshot_edges import (
    SNAPSHOT_COVERAGE_SCHEMA,
    SNAPSHOT_EDGES_SCHEMA,
    SNAPSHOT_MODULES_SCHEMA,
    UNRESOLVED_IMPORTS_SCHEMA,
)
from revarq.adapters.storage.schemas.snapshots import SNAPSHOTS_SCHEMA
from revarq.adapters.storage.schemas.study_metrics import (
    MODULE_PAIR_SCHEMA,
    MODULE_TOTAL_SCHEMA,
    RELIABILITY_SCHEMA,
    REPOSITORY_REVIEW_SCHEMA,
    REPOSITORY_WINDOW_SCHEMA,
    STUDY_PULL_REQUEST_SCHEMA,
)
from revarq.domain.models.member import Member
from revarq.ports.csv_export import ExportFile

__all__ = ["EXPORTED_SCHEMAS", "export_files"]

_MEMBER_SCHEMAS: Final[tuple[Schema[Any], ...]] = (
    CANDIDATES_SCHEMA,
    CANDIDATE_DECISION_SCHEMA,
    CANDIDATE_STRUCTURE_SCHEMA,
    CANDIDATE_EVALUATION_SCHEMA,
    RAW_EVIDENCE_SCHEMA,
    FUNNEL_EVENT_SCHEMA,
    REPOS_SCHEMA,
    RELEASES_SCHEMA,
    SNAPSHOTS_SCHEMA,
    PULL_REQUESTS_SCHEMA,
    PULL_REQUEST_FILES_SCHEMA,
    REVIEWS_SCHEMA,
    INLINE_COMMENTS_SCHEMA,
    CONVERSATION_COMMENTS_SCHEMA,
    PULL_REQUEST_COMMITS_SCHEMA,
    EDGES_SCHEMA,
    COUPLING_SCHEMA,
    DELTAS_SCHEMA,
    MODULES_SCHEMA,
    MODULE_SUMMARIES_SCHEMA,
    SNAPSHOT_COVERAGE_SCHEMA,
    SNAPSHOT_EDGES_SCHEMA,
    UNRESOLVED_IMPORTS_SCHEMA,
    SNAPSHOT_MODULES_SCHEMA,
    PR_EDGES_SCHEMA,
    MODULE_WINDOWS_SCHEMA,
    DIFF_LOCAL_SCHEMA,
)
_CONSOLIDATED_SCHEMAS: Final[tuple[Schema[Any], ...]] = (
    *_MEMBER_SCHEMAS[6:],
    PULL_REQUEST_METRICS_SCHEMA,
    RELEASE_METRICS_SCHEMA,
    PULL_REQUEST_SAR_SCHEMA,
    MODULE_WINDOW_SAR_SCHEMA,
    MODULE_PAIR_SCHEMA,
    MODULE_TOTAL_SCHEMA,
    REPOSITORY_REVIEW_SCHEMA,
    STUDY_PULL_REQUEST_SCHEMA,
    REPOSITORY_WINDOW_SCHEMA,
    RELIABILITY_SCHEMA,
)
_FINAL_SCHEMAS: Final[tuple[Schema[Any], ...]] = (REPOS_SCHEMA,)

EXPORTED_SCHEMAS: Final[tuple[Schema[Any], ...]] = (
    *_MEMBER_SCHEMAS,
    PULL_REQUEST_METRICS_SCHEMA,
    RELEASE_METRICS_SCHEMA,
    PULL_REQUEST_SAR_SCHEMA,
    MODULE_WINDOW_SAR_SCHEMA,
    MODULE_PAIR_SCHEMA,
    MODULE_TOTAL_SCHEMA,
    REPOSITORY_REVIEW_SCHEMA,
    STUDY_PULL_REQUEST_SCHEMA,
    REPOSITORY_WINDOW_SCHEMA,
    RELIABILITY_SCHEMA,
)


def export_files(  # noqa: PLR0913 - o integrante e o grupo são parâmetros distintos
    backend: StorageBackend,
    target_dir: Path,
    member: Member,
    *,
    consolidated: str,
    final: str,
    members: Sequence[Member] = tuple(Member),
) -> list[ExportFile]:
    """Os arquivos a exportar, em ordem estável: um por integrante de ``members``,
    consolidado e final.

    Os arquivos do ``member`` configurado saem sempre (só o cabeçalho, se a tabela estiver vazia).
    Os dos outros integrantes e os consolidados só saem quando têm linhas. O checkpoint
    (``progresso``) não é dado coletado e não entra.
    """
    builder = _FileBuilder(backend, target_dir)
    files: list[ExportFile] = []
    for other in members:
        files += builder.files(_MEMBER_SCHEMAS, other.value, required=other is member)
    files += builder.files(_CONSOLIDATED_SCHEMAS, consolidated, required=False)
    files += builder.files(_FINAL_SCHEMAS, final, required=False)
    return files


class _FileBuilder:
    def __init__(self, backend: StorageBackend, target_dir: Path) -> None:
        self._backend = backend
        self._target_dir = target_dir
        self._writer = AtomicFileWriter()

    def files(
        self, schemas: tuple[Schema[Any], ...], suffix: str, *, required: bool
    ) -> list[ExportFile]:
        return [self._file(schema, suffix, required=required) for schema in schemas]

    def _file[R](self, schema: Schema[R], suffix: str, *, required: bool) -> ExportFile:
        name = f"{schema.name}_{suffix}"
        exporter = CsvTableExporter(
            self._backend.reader(schema, suffix),
            schema,
            self._target_dir / f"{name}.csv",
            self._writer,
            required=required,
        )
        return ExportFile(name, schema.name, exporter.export)
