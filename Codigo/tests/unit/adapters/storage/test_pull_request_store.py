"""``StoragePullRequestStore``: um PR e suas linhas filhas, em qualquer backend."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.pull_request_store import StoragePullRequestStore
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.pull_request_commits import PULL_REQUEST_COMMITS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_files import PULL_REQUEST_FILES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_reviews import REVIEWS_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.sqlite.sqlite_storage_backend import SqliteStorageBackend
from revarq.domain.errors import ContractViolation
from tests.fakes.contract_builders import bundle, pull_request_record, repo
from tests.fakes.detail_builders import commit_row, file_row, review_row

type _Factory = Callable[[Path], StorageBackend]

_FACTORIES: dict[str, _Factory] = {"csv": CsvStorageBackend, "sqlite": SqliteStorageBackend}
_REPO = repo("o/r")
_OTHER = repo("x/y")


@pytest.fixture(params=sorted(_FACTORIES))
def backend(request: pytest.FixtureRequest, tmp_path: Path) -> StorageBackend:
    return _FACTORIES[request.param](tmp_path)


@pytest.fixture
def store(backend: StorageBackend) -> StoragePullRequestStore:
    return StoragePullRequestStore(backend, "P1")


def _broken(pr_id: int) -> object:
    """Um PR cujas linhas de commit repetem a chave: a gravação falha no meio."""
    return replace(bundle(pr_id), commits=(commit_row(pr_id, "a"), commit_row(pr_id, "a")))


def test_a_repository_without_pull_requests_has_no_records(
    store: StoragePullRequestStore,
) -> None:
    assert store.records_of(_REPO) == []


def test_a_saved_pull_request_is_listed_with_its_children(
    store: StoragePullRequestStore, backend: StorageBackend
) -> None:
    store.save(bundle(1))

    assert store.records_of(_REPO) == [pull_request_record(1)]
    assert backend.reader(PULL_REQUEST_FILES_SCHEMA, "P1").read_all() == [file_row(1)]
    assert backend.reader(REVIEWS_SCHEMA, "P1").read_all() == [review_row(1)]
    assert backend.reader(PULL_REQUEST_COMMITS_SCHEMA, "P1").read_all() == [commit_row(1)]


def test_records_are_listed_per_repository(store: StoragePullRequestStore) -> None:
    store.save(bundle(1))
    store.save(bundle(2, "x/y"))

    assert [r.pr_id for r in store.records_of(_REPO)] == [1]
    assert [r.pr_id for r in store.records_of(_OTHER)] == [2]


def test_saving_again_replaces_the_children_without_leaving_stale_rows(
    store: StoragePullRequestStore, backend: StorageBackend
) -> None:
    store.save(replace(bundle(1), files=(file_row(1, "a.py"), file_row(1, "b.py"))))

    store.save(replace(bundle(1), files=(file_row(1, "c.py"),)))

    files = backend.reader(PULL_REQUEST_FILES_SCHEMA, "P1").read_all()
    assert [f.path for f in files] == ["c.py"]
    assert len(store.records_of(_REPO)) == 1


def test_a_failed_save_never_leaves_a_pull_request_row_without_its_children(
    store: StoragePullRequestStore, backend: StorageBackend
) -> None:
    store.save(bundle(1))

    with pytest.raises(ContractViolation, match="duplicated"):
        store.save(_broken(2))  # type: ignore[arg-type]

    assert [r.pr_id for r in store.records_of(_REPO)] == [1]
    schemas: tuple[Schema[Any], ...] = (
        PULL_REQUEST_FILES_SCHEMA,
        REVIEWS_SCHEMA,
        PULL_REQUEST_COMMITS_SCHEMA,
    )
    for schema in schemas:
        stored = {row.pr_id for row in backend.reader(schema, "P1").read_all()}
        assert 1 in stored


def test_sqlite_leaves_no_children_of_a_failed_save(tmp_path: Path) -> None:
    backend = SqliteStorageBackend(tmp_path)
    store = StoragePullRequestStore(backend, "P1")

    with pytest.raises(ContractViolation, match="duplicated"):
        store.save(_broken(2))  # type: ignore[arg-type]

    assert backend.reader(PULL_REQUEST_FILES_SCHEMA, "P1").read_all() == []
    assert backend.reader(REVIEWS_SCHEMA, "P1").read_all() == []


def test_csv_redoes_a_pull_request_whose_save_failed_in_the_middle(tmp_path: Path) -> None:
    backend = CsvStorageBackend(tmp_path)
    store = StoragePullRequestStore(backend, "P1")
    with pytest.raises(ContractViolation, match="duplicated"):
        store.save(_broken(2))  # type: ignore[arg-type]
    assert store.records_of(_REPO) == []  # sem a linha do PR, ele conta como não coletado

    store.save(bundle(2))

    assert [r.pr_id for r in store.records_of(_REPO)] == [2]
    assert len(backend.reader(REVIEWS_SCHEMA, "P1").read_all()) == 1


def test_updating_records_rewrites_only_the_pull_request_rows(
    store: StoragePullRequestStore, backend: StorageBackend
) -> None:
    store.save(bundle(1))
    store.save(bundle(2))
    store.save(bundle(3, "x/y"))

    store.update_records(_REPO, [replace(r, in_delta_sample=True) for r in store.records_of(_REPO)])

    assert all(r.in_delta_sample for r in store.records_of(_REPO))
    assert not store.records_of(_OTHER)[0].in_delta_sample
    assert len(backend.reader(REVIEWS_SCHEMA, "P1").read_all()) == 3


def test_updating_with_records_of_another_repository_is_refused(
    store: StoragePullRequestStore,
) -> None:
    with pytest.raises(ContractViolation, match="scope"):
        store.update_records(_REPO, [pull_request_record(1, "x/y")])


def test_removing_a_repository_deletes_its_rows_in_every_table(
    store: StoragePullRequestStore, backend: StorageBackend
) -> None:
    store.save(bundle(1))
    store.save(bundle(2, "x/y"))

    store.remove_repository(_REPO)

    assert store.records_of(_REPO) == []
    assert [r.repo_id for r in backend.reader(REVIEWS_SCHEMA, "P1").read_all()] == [_OTHER]
    assert [r.repo_id for r in backend.reader(PULL_REQUESTS_SCHEMA, "P1").read_all()] == [_OTHER]
