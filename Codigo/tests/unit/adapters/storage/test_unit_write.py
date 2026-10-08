"""``StorageBackend.write_unit``: várias tabelas de um integrante numa só unidade de gravação.

Rodado nos dois backends. O CSV grava tabela a tabela, na ordem dada; o SQLite grava tudo numa
transação. A garantia que vale para os dois é a de ordem: a última tabela só é gravada depois de
todas as anteriores.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from revarq.adapters.storage.backend import StorageBackend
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
from revarq.adapters.storage.unit_write import UnitWrite
from revarq.domain.errors import ContractViolation
from tests.fakes.contract_builders import pull_request_record, repo
from tests.fakes.detail_builders import (
    commit_row,
    conversation_row,
    file_row,
    inline_row,
    review_row,
)

type _Factory = Callable[[Path], StorageBackend]

_FACTORIES: dict[str, _Factory] = {"csv": CsvStorageBackend, "sqlite": SqliteStorageBackend}
_MEGABYTE = 1024 * 1024
_HARD_TEXT = 'ação — 日本語 \U0001f600, "aspas", vírgula;\n\tlinha nova\r\n\r fim,'
_REPO = repo("o/r")


@pytest.fixture(params=sorted(_FACTORIES))
def backend(request: pytest.FixtureRequest, tmp_path: Path) -> StorageBackend:
    return _FACTORIES[request.param](tmp_path)


def _scope(pr_id: int) -> dict[str, object]:
    return {"repo_id": _REPO, "pr_id": pr_id}


def _writes(pr_id: int, **records: tuple[Any, ...]) -> list[UnitWrite[Any]]:
    """Uma gravação por tabela, com a linha do PR por último."""
    tables: list[tuple[Schema[Any], str, tuple[Any, ...]]] = [
        (PULL_REQUEST_FILES_SCHEMA, "files", (file_row(pr_id),)),
        (REVIEWS_SCHEMA, "reviews", (review_row(pr_id),)),
        (INLINE_COMMENTS_SCHEMA, "inline", (inline_row(pr_id),)),
        (CONVERSATION_COMMENTS_SCHEMA, "conversation", (conversation_row(pr_id),)),
        (PULL_REQUEST_COMMITS_SCHEMA, "commits", (commit_row(pr_id),)),
        (PULL_REQUESTS_SCHEMA, "pull_request", (pull_request_record(pr_id),)),
    ]
    return [
        UnitWrite(schema, _scope(pr_id), records.get(name, default))
        for schema, name, default in tables
    ]


def _read[R](backend: StorageBackend, schema: Schema[R]) -> list[R]:
    return backend.reader(schema, "P1").read_all()


def test_every_table_of_the_unit_is_written(backend: StorageBackend) -> None:
    backend.write_unit("P1", _writes(1))

    assert _read(backend, PULL_REQUESTS_SCHEMA) == [pull_request_record(1)]
    assert _read(backend, PULL_REQUEST_FILES_SCHEMA) == [file_row(1)]
    assert _read(backend, REVIEWS_SCHEMA) == [review_row(1)]
    assert _read(backend, INLINE_COMMENTS_SCHEMA) == [inline_row(1)]
    assert _read(backend, CONVERSATION_COMMENTS_SCHEMA) == [conversation_row(1)]
    assert _read(backend, PULL_REQUEST_COMMITS_SCHEMA) == [commit_row(1)]


def test_other_pull_requests_are_left_alone(backend: StorageBackend) -> None:
    backend.write_unit("P1", _writes(1))
    backend.write_unit("P1", _writes(2))

    backend.write_unit("P1", _writes(1, reviews=()))

    assert [r.pr_id for r in _read(backend, REVIEWS_SCHEMA)] == [2]
    assert sorted(r.pr_id for r in _read(backend, PULL_REQUESTS_SCHEMA)) == [1, 2]


def test_writing_a_unit_again_replaces_its_rows_and_is_idempotent(backend: StorageBackend) -> None:
    backend.write_unit("P1", _writes(1, files=(file_row(1, "a.py"), file_row(1, "b.py"))))
    backend.write_unit("P1", _writes(1, files=(file_row(1, "c.py"),)))
    backend.write_unit("P1", _writes(1, files=(file_row(1, "c.py"),)))

    assert [r.path for r in _read(backend, PULL_REQUEST_FILES_SCHEMA)] == ["c.py"]
    assert len(_read(backend, PULL_REQUESTS_SCHEMA)) == 1


def test_a_write_without_records_removes_the_scope(backend: StorageBackend) -> None:
    backend.write_unit("P1", _writes(1))
    backend.write_unit("P1", _writes(2))

    backend.write_unit(
        "P1",
        [
            UnitWrite(PULL_REQUESTS_SCHEMA, {"repo_id": _REPO}, ()),
            UnitWrite(REVIEWS_SCHEMA, _scope(1), ()),
        ],
    )

    assert _read(backend, PULL_REQUESTS_SCHEMA) == []
    assert [r.pr_id for r in _read(backend, REVIEWS_SCHEMA)] == [2]


def test_text_with_commas_quotes_newlines_emoji_and_a_megabyte_round_trips(
    backend: StorageBackend,
) -> None:
    huge = (_HARD_TEXT * 40_000)[:_MEGABYTE]
    writes = _writes(
        1,
        reviews=(review_row(1, body=huge),),
        inline=(inline_row(1, body=_HARD_TEXT),),
        conversation=(conversation_row(1, body=huge),),
    )

    backend.write_unit("P1", writes)

    assert _read(backend, REVIEWS_SCHEMA)[0].body == huge
    assert _read(backend, INLINE_COMMENTS_SCHEMA)[0].body == _HARD_TEXT
    assert _read(backend, CONVERSATION_COMMENTS_SCHEMA)[0].body == huge


def test_a_failure_in_the_middle_never_leaves_the_last_table_written(
    backend: StorageBackend,
) -> None:
    broken = _writes(1, conversation=(conversation_row(1, "dup"), conversation_row(1, "dup")))

    with pytest.raises(ContractViolation, match="duplicated"):
        backend.write_unit("P1", broken)

    assert _read(backend, PULL_REQUESTS_SCHEMA) == []
    assert _read(backend, PULL_REQUEST_COMMITS_SCHEMA) == []


def test_sqlite_rolls_every_table_back_when_one_fails(tmp_path: Path) -> None:
    backend = SqliteStorageBackend(tmp_path)
    backend.write_unit("P1", _writes(1))
    broken = _writes(2, commits=(commit_row(2, "a"), commit_row(2, "a")))

    with pytest.raises(ContractViolation, match="duplicated"):
        backend.write_unit("P1", broken)

    assert [r.pr_id for r in _read(backend, PULL_REQUEST_FILES_SCHEMA)] == [1]
    assert [r.pr_id for r in _read(backend, REVIEWS_SCHEMA)] == [1]
    assert [r.pr_id for r in _read(backend, PULL_REQUESTS_SCHEMA)] == [1]


def test_csv_keeps_the_tables_written_before_the_failure(tmp_path: Path) -> None:
    backend = CsvStorageBackend(tmp_path)
    broken = _writes(1, commits=(commit_row(1, "a"), commit_row(1, "a")))

    with pytest.raises(ContractViolation, match="duplicated"):
        backend.write_unit("P1", broken)

    assert [r.pr_id for r in _read(backend, REVIEWS_SCHEMA)] == [1]
    assert _read(backend, PULL_REQUESTS_SCHEMA) == []


def test_a_unit_write_refuses_records_outside_its_scope() -> None:
    with pytest.raises(ContractViolation, match="scope"):
        UnitWrite(REVIEWS_SCHEMA, _scope(1), (review_row(2),))


def test_a_unit_write_refuses_an_empty_scope() -> None:
    with pytest.raises(ContractViolation, match="scope"):
        UnitWrite(REVIEWS_SCHEMA, {}, ())


def test_a_unit_write_refuses_an_unknown_scope_attribute() -> None:
    with pytest.raises(ContractViolation, match="attribute"):
        UnitWrite(REVIEWS_SCHEMA, {"nope": 1}, ())


def test_a_new_backend_sees_a_unit_written_by_another(
    backend: StorageBackend, tmp_path: Path
) -> None:
    backend.write_unit("P1", _writes(1))
    same_kind = type(backend)(tmp_path)  # type: ignore[call-arg]

    assert _read(same_kind, PULL_REQUESTS_SCHEMA) == [pull_request_record(1)]
