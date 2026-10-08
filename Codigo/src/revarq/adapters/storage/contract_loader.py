"""Leitor do contrato de um integrante, com checagem de chave duplicada (3.9)."""

import csv
import sqlite3
from collections import Counter
from typing import Final

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.coupling import COUPLING_SCHEMA
from revarq.adapters.storage.schemas.deltas import DELTAS_SCHEMA
from revarq.adapters.storage.schemas.diff_local import DIFF_LOCAL_SCHEMA
from revarq.adapters.storage.schemas.edges import EDGES_SCHEMA
from revarq.adapters.storage.schemas.module_windows import MODULE_WINDOWS_SCHEMA
from revarq.adapters.storage.schemas.modules import MODULE_SUMMARIES_SCHEMA, MODULES_SCHEMA
from revarq.adapters.storage.schemas.pr_edges import PR_EDGES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_commits import PULL_REQUEST_COMMITS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_conversation_comments import (
    CONVERSATION_COMMENTS_SCHEMA,
)
from revarq.adapters.storage.schemas.pull_request_files import PULL_REQUEST_FILES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_inline_comments import INLINE_COMMENTS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_reviews import REVIEWS_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.schemas.releases import RELEASES_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.adapters.storage.schemas.snapshot_edges import (
    SNAPSHOT_EDGES_SCHEMA,
    SNAPSHOT_MODULES_SCHEMA,
    UNRESOLVED_IMPORTS_SCHEMA,
)
from revarq.adapters.storage.schemas.snapshots import SNAPSHOTS_SCHEMA
from revarq.domain.errors import ContractViolation
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation
from revarq.ports.contract_source import LoadedContract

__all__ = ["CsvContractLoader"]

_DUPLICATE_KEY: Final = "duplicate_key"
_FORMAT: Final = "format"
_WHOLE_FILE: Final = "(arquivo)"
_NO_KEY: Final = "(vazia)"
_KEY_SEPARATOR: Final = ","
_READ_ERRORS: Final = (
    ContractViolation,
    OSError,
    UnicodeDecodeError,
    csv.Error,
    sqlite3.Error,
)


class CsvContractLoader:
    """Implementa ``ContractSource`` sobre qualquer backend de storage (CSV ou SQLite)."""

    def __init__(self, backend: StorageBackend) -> None:
        self._backend = backend

    def load(self, member: Member, justified: frozenset[RepoId]) -> LoadedContract:
        """Lê os vinte arquivos ``_Pn``; erro de leitura e chave repetida viram violações.

        Os arquivos aparecem nas violações pelo nome do schema (``pr_dados.csv``), o
        integrante já consta no relatório. A violação ``format`` cobre também os
        invariantes dos registros e descarta o arquivo inteiro (dataset vazio nele).
        """
        violations: list[Violation] = []
        dataset = ContractDataset(
            repositories=self._read(REPOS_SCHEMA, member, violations),
            releases=self._read(RELEASES_SCHEMA, member, violations),
            pull_requests=self._read(PULL_REQUESTS_SCHEMA, member, violations),
            edges=self._read(EDGES_SCHEMA, member, violations),
            couplings=self._read(COUPLING_SCHEMA, member, violations),
            deltas=self._read(DELTAS_SCHEMA, member, violations),
            justified_short_repos=justified,
            files=self._read(PULL_REQUEST_FILES_SCHEMA, member, violations),
            reviews=self._read(REVIEWS_SCHEMA, member, violations),
            inline_comments=self._read(INLINE_COMMENTS_SCHEMA, member, violations),
            conversation_comments=self._read(CONVERSATION_COMMENTS_SCHEMA, member, violations),
            commits=self._read(PULL_REQUEST_COMMITS_SCHEMA, member, violations),
            snapshots=self._read(SNAPSHOTS_SCHEMA, member, violations),
            modules=self._read(MODULES_SCHEMA, member, violations),
            module_summaries=self._read(MODULE_SUMMARIES_SCHEMA, member, violations),
            snapshot_edges=self._read(SNAPSHOT_EDGES_SCHEMA, member, violations),
            unresolved_imports=self._read(UNRESOLVED_IMPORTS_SCHEMA, member, violations),
            snapshot_modules=self._read(SNAPSHOT_MODULES_SCHEMA, member, violations),
            pr_edges=self._read(PR_EDGES_SCHEMA, member, violations),
            module_windows=self._read(MODULE_WINDOWS_SCHEMA, member, violations),
            diff_local=self._read(DIFF_LOCAL_SCHEMA, member, violations),
        )
        return LoadedContract(dataset, tuple(violations))

    def _read[R](
        self, schema: Schema[R], member: Member, violations: list[Violation]
    ) -> tuple[R, ...]:
        file_name = f"{schema.name}.csv"
        try:
            records = self._backend.reader(schema, member.value).read_all()
        except _READ_ERRORS as error:
            violations.append(Violation(_FORMAT, file_name, _WHOLE_FILE, str(error)))
            return ()
        violations.extend(_duplicate_violations(schema, file_name, records))
        return tuple(records)


def _duplicate_violations[R](
    schema: Schema[R], file_name: str, records: list[R]
) -> list[Violation]:
    counts = Counter(_key_text(schema, record) for record in records)
    return [
        Violation(_DUPLICATE_KEY, file_name, key, f"key appears {count} times")
        for key, count in sorted(counts.items())
        if count > 1
    ]


def _key_text[R](schema: Schema[R], record: R) -> str:
    key = schema.key_of(schema.encode(record))
    return _KEY_SEPARATOR.join(key) or _NO_KEY
