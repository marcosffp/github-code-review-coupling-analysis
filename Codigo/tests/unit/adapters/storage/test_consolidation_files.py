from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.consolidation_files import consolidation_file
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.pull_request_commits import PULL_REQUEST_COMMITS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_conversation_comments import (
    CONVERSATION_COMMENTS_SCHEMA,
)
from revarq.adapters.storage.schemas.pull_request_files import PULL_REQUEST_FILES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_inline_comments import INLINE_COMMENTS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_reviews import REVIEWS_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.sqlite.sqlite_storage_backend import SqliteStorageBackend
from revarq.domain.models.member import Member
from tests.fakes.contract_builders import pull_request_record, repo
from tests.fakes.detail_builders import (
    commit_row,
    conversation_row,
    file_row,
    inline_row,
    review_row,
)


def test_reads_each_member_file_and_writes_the_target(tmp_path: Path) -> None:
    backend = CsvStorageBackend(tmp_path)
    record = pull_request_record(4, "a/b")
    backend.writer(PULL_REQUESTS_SCHEMA, "P2").overwrite([record])

    file = consolidation_file(backend, PULL_REQUESTS_SCHEMA, "consolidado")

    assert file.name == "pr_dados"
    assert file.read_member(Member.P2).read_all() == [record]
    assert file.read_member(Member.P1).read_all() == []
    assert file.key_of(record) == ("a__b", "4")
    assert file.repo_of(record) == repo("a/b")
    file.target.overwrite([record])
    assert backend.reader(PULL_REQUESTS_SCHEMA, "consolidado").read_all() == [record]


@pytest.mark.parametrize(
    ("schema", "row", "key"),
    [
        (PULL_REQUEST_FILES_SCHEMA, file_row(4, "x.py", "a/b"), ("a__b", "4", "x.py")),
        (REVIEWS_SCHEMA, review_row(4, "rv", "a/b"), ("a__b", "4", "rv")),
        (INLINE_COMMENTS_SCHEMA, inline_row(4, "c", "a/b"), ("a__b", "4", "c")),
        (CONVERSATION_COMMENTS_SCHEMA, conversation_row(4, "i", "a/b"), ("a__b", "4", "i")),
        (PULL_REQUEST_COMMITS_SCHEMA, commit_row(4, "c", 1, "a/b"), ("a__b", "4", "c" * 40)),
    ],
)
@pytest.mark.parametrize("factory", [CsvStorageBackend, SqliteStorageBackend])
def test_the_detail_tables_consolidate_by_repository_key(
    tmp_path: Path,
    factory: Callable[[Path], StorageBackend],
    schema: Schema[Any],
    row: Any,
    key: Any,
) -> None:
    backend = factory(tmp_path)
    backend.writer(schema, "P3").overwrite([row])

    file = consolidation_file(backend, schema, "consolidado")

    assert file.read_member(Member.P3).read_all() == [row]
    assert file.key_of(row) == key
    assert file.repo_of(row) == repo("a/b")
