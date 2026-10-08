"""Contrato das portas ``RecordReader``/``RecordWriter``, rodado em todos os backends."""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schemas.progress import PROGRESS_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.schemas.releases import RELEASES_SCHEMA
from revarq.adapters.storage.sqlite.sqlite_storage_backend import SqliteStorageBackend
from revarq.domain.errors import ContractViolation
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from tests.fakes.contract_builders import pull_request_record, release

type _Factory = Callable[[Path], StorageBackend]

_FACTORIES: dict[str, _Factory] = {"csv": CsvStorageBackend, "sqlite": SqliteStorageBackend}
_MEGABYTE = 1024 * 1024
_NOW = datetime(2026, 2, 1, tzinfo=UTC)


@pytest.fixture(params=sorted(_FACTORIES))
def factory(request: pytest.FixtureRequest) -> _Factory:
    return _FACTORIES[request.param]


@pytest.fixture
def backend(factory: _Factory, tmp_path: Path) -> StorageBackend:
    return factory(tmp_path)


def _unit(repo: str) -> Callable[[ReleaseRecord], bool]:
    return lambda record: record.repo_id == RepoId.from_full_name(repo)


def test_reading_before_any_write_gives_nothing(backend: StorageBackend) -> None:
    assert backend.reader(RELEASES_SCHEMA, "P1").read_all() == []


def test_overwrite_then_read_is_ordered_by_the_textual_key(backend: StorageBackend) -> None:
    records = [release(1, "b/b"), release(0, "b/b"), release(1, "a/a"), release(0, "a/a")]

    backend.writer(RELEASES_SCHEMA, "P1").overwrite(records)

    read = backend.reader(RELEASES_SCHEMA, "P1").read_all()
    assert [(r.repo_id.value, r.release_index.position) for r in read] == [
        ("a__a", 0),
        ("a__a", 1),
        ("b__b", 0),
        ("b__b", 1),
    ]


def test_integer_keys_are_ordered_as_text_like_the_csv_files(backend: StorageBackend) -> None:
    backend.writer(PULL_REQUESTS_SCHEMA, "P1").overwrite(
        [pull_request_record(9), pull_request_record(10), pull_request_record(2)]
    )

    read = backend.reader(PULL_REQUESTS_SCHEMA, "P1").read_all()

    assert [r.pr_id for r in read] == [10, 2, 9]


def test_replace_matching_swaps_only_the_selected_records(backend: StorageBackend) -> None:
    writer = backend.writer(RELEASES_SCHEMA, "P1")
    writer.overwrite([release(0, "a/a"), release(0, "b/b")])

    writer.replace_matching(_unit("a/a"), [release(0, "a/a", commit_char="c")])

    read = backend.reader(RELEASES_SCHEMA, "P1").read_all()
    assert {(r.repo_id.value, r.commit_sha.value[0]) for r in read} == {
        ("a__a", "c"),
        ("b__b", "a"),
    }


def test_replacing_the_same_unit_twice_is_idempotent(backend: StorageBackend) -> None:
    writer = backend.writer(RELEASES_SCHEMA, "P1")
    reader = backend.reader(RELEASES_SCHEMA, "P1")
    writer.overwrite([release(0, "b/b")])

    writer.replace_matching(_unit("a/a"), [release(0, "a/a"), release(1, "a/a")])
    first = reader.read_all()
    writer.replace_matching(_unit("a/a"), [release(0, "a/a"), release(1, "a/a")])

    assert reader.read_all() == first


def test_replace_matching_with_no_new_records_removes_the_unit(backend: StorageBackend) -> None:
    writer = backend.writer(RELEASES_SCHEMA, "P1")
    writer.overwrite([release(0, "a/a"), release(0, "b/b")])

    writer.replace_matching(_unit("a/a"), [])

    read = backend.reader(RELEASES_SCHEMA, "P1").read_all()
    assert [r.repo_id.value for r in read] == ["b__b"]


def test_replace_matching_accepts_any_predicate(backend: StorageBackend) -> None:
    writer = backend.writer(RELEASES_SCHEMA, "P1")
    writer.overwrite([release(position, "a/a") for position in range(4)])

    writer.replace_matching(lambda record: record.release_index.position % 2 == 1, [])

    read = backend.reader(RELEASES_SCHEMA, "P1").read_all()
    assert [r.release_index.position for r in read] == [0, 2]


def test_duplicated_keys_are_refused_and_the_previous_content_stays(
    backend: StorageBackend,
) -> None:
    writer = backend.writer(RELEASES_SCHEMA, "P1")
    writer.overwrite([release(0, "a/a"), release(0, "b/b")])

    with pytest.raises(ContractViolation, match="duplicated"):
        writer.replace_matching(_unit("a/a"), [release(1, "a/a"), release(1, "a/a")])
    with pytest.raises(ContractViolation, match="duplicated"):
        writer.overwrite([release(0, "c/c"), release(0, "c/c")])

    read = backend.reader(RELEASES_SCHEMA, "P1").read_all()
    assert [r.repo_id.value for r in read] == ["a__a", "b__b"]


def test_a_new_backend_on_the_same_directory_sees_the_data(
    factory: _Factory, tmp_path: Path
) -> None:
    factory(tmp_path).writer(RELEASES_SCHEMA, "P1").overwrite([release(0, "a/a")])

    read = factory(tmp_path).reader(RELEASES_SCHEMA, "P1").read_all()

    assert read == [release(0, "a/a")]


def test_suffixes_keep_files_apart(backend: StorageBackend) -> None:
    backend.writer(RELEASES_SCHEMA, "P1").overwrite([release(0, "a/a")])
    backend.writer(RELEASES_SCHEMA, "P2").overwrite([release(0, "b/b")])

    assert backend.reader(RELEASES_SCHEMA, "P1").read_all() == [release(0, "a/a")]
    assert backend.reader(RELEASES_SCHEMA, "P2").read_all() == [release(0, "b/b")]


def test_every_field_type_round_trips(backend: StorageBackend) -> None:
    record = replace(
        pull_request_record(7),
        touched_modules=("core", "ui/\u03b1"),
        touched_module_count=2,
        merge_time_hours=12.5,
        in_delta_sample=True,
    )
    other = replace(
        pull_request_record(8), touched_modules=(), touched_module_count=0, in_delta_sample=False
    )

    backend.writer(PULL_REQUESTS_SCHEMA, "P1").overwrite([record, other])

    read = backend.reader(PULL_REQUESTS_SCHEMA, "P1").read_all()
    assert {r.pr_id: r for r in read} == {7: record, 8: other}


def test_decimals_come_back_rounded_to_the_contract_precision(backend: StorageBackend) -> None:
    record = replace(pull_request_record(1), merge_time_hours=1.23456)

    backend.writer(PULL_REQUESTS_SCHEMA, "P1").overwrite([record])

    assert backend.reader(PULL_REQUESTS_SCHEMA, "P1").read_all()[0].merge_time_hours == 1.23


def test_large_text_and_unicode_survive_untouched(backend: StorageBackend) -> None:
    text = ('ação — 日本語 \U0001f600, "aspas", vírgula,\nlinha nova\r\n' * 30_000)[:_MEGABYTE]
    record = ProgressRecord("collect-prs", "repo", ProgressStatus.FAILURE, _NOW, text)

    backend.writer(PROGRESS_SCHEMA, "P1").overwrite([record])

    assert backend.reader(PROGRESS_SCHEMA, "P1").read_all() == [record]


def test_an_optional_value_can_be_missing(backend: StorageBackend) -> None:
    record = ProgressRecord("collect-prs", "repo", ProgressStatus.OK, _NOW, None)

    backend.writer(PROGRESS_SCHEMA, "P1").overwrite([record])

    assert backend.reader(PROGRESS_SCHEMA, "P1").read_all() == [record]


def test_replace_matching_many_replaces_several_units_at_once(backend: StorageBackend) -> None:
    writer = backend.writer(RELEASES_SCHEMA, "P1")
    many = writer.replace_matching_many  # type: ignore[attr-defined]
    writer.overwrite([release(0, "a/a"), release(0, "b/b"), release(0, "c/c")])

    many(
        lambda record: record.repo_id.value in {"a__a", "b__b"},
        [release(1, "a/a"), release(1, "b/b")],
    )

    read = backend.reader(RELEASES_SCHEMA, "P1").read_all()
    assert [(r.repo_id.value, r.release_index.position) for r in read] == [
        ("a__a", 1),
        ("b__b", 1),
        ("c__c", 0),
    ]
