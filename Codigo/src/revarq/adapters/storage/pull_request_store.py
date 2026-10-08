"""``PullRequestStore`` sobre qualquer backend de storage (CSV ou SQLite)."""

from collections.abc import Sequence
from typing import Any

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.pull_request_commits import PULL_REQUEST_COMMITS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_conversation_comments import (
    CONVERSATION_COMMENTS_SCHEMA,
)
from revarq.adapters.storage.schemas.pull_request_files import PULL_REQUEST_FILES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_inline_comments import INLINE_COMMENTS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_reviews import REVIEWS_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.unit_write import UnitWrite
from revarq.domain.models.pull_request_bundle import PullRequestBundle
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repo_id import RepoId

__all__ = ["StoragePullRequestStore"]

_CHILD_SCHEMAS: tuple[Schema[Any], ...] = (
    PULL_REQUEST_FILES_SCHEMA,
    REVIEWS_SCHEMA,
    INLINE_COMMENTS_SCHEMA,
    CONVERSATION_COMMENTS_SCHEMA,
    PULL_REQUEST_COMMITS_SCHEMA,
)


class StoragePullRequestStore:
    """Os PRs de um integrante (``suffix``), com a garantia descrita em ``PullRequestStore``.

    A atomicidade vem de ``StorageBackend.write_unit``; este objeto só decide a ordem: filhos
    primeiro e a linha do PR por último ao gravar, a linha do PR primeiro ao apagar. É seguro
    para várias threads porque o backend serializa as unidades.
    """

    def __init__(self, backend: StorageBackend, suffix: str) -> None:
        self._backend = backend
        self._suffix = suffix

    def records_of(self, repo: RepoId) -> list[PullRequestRecord]:
        records = self._backend.reader(PULL_REQUESTS_SCHEMA, self._suffix).read_all()
        return [record for record in records if record.repo_id == repo]

    def save(self, bundle: PullRequestBundle) -> None:
        scope = {"repo_id": bundle.pull_request.repo_id, "pr_id": bundle.pull_request.pr_id}
        children = (
            bundle.files,
            bundle.reviews,
            bundle.inline_comments,
            bundle.conversation_comments,
            bundle.commits,
        )
        writes: list[UnitWrite[Any]] = [
            UnitWrite(schema, scope, rows)
            for schema, rows in zip(_CHILD_SCHEMAS, children, strict=True)
        ]
        writes.append(UnitWrite(PULL_REQUESTS_SCHEMA, scope, (bundle.pull_request,)))
        self._backend.write_unit(self._suffix, writes)

    def update_records(self, repo: RepoId, records: Sequence[PullRequestRecord]) -> None:
        write = UnitWrite(PULL_REQUESTS_SCHEMA, {"repo_id": repo}, tuple(records))
        self._backend.write_unit(self._suffix, [write])

    def remove_repository(self, repo: RepoId) -> None:
        scope = {"repo_id": repo}
        schemas = (PULL_REQUESTS_SCHEMA, *_CHILD_SCHEMAS)
        self._backend.write_unit(self._suffix, [UnitWrite(s, scope, ()) for s in schemas])
