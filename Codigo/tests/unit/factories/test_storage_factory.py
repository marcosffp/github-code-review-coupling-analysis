from pathlib import Path

import pytest

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.sqlite.sqlite_storage_backend import SqliteStorageBackend
from revarq.domain.errors import ConfigurationError
from revarq.factories.storage_factory import BackendBuilder, StorageFactory


def test_creates_csv_backend_by_default(tmp_path: Path) -> None:
    assert isinstance(StorageFactory().create("csv", tmp_path), CsvStorageBackend)


def test_creates_the_sqlite_backend(tmp_path: Path) -> None:
    assert isinstance(StorageFactory().create("sqlite", tmp_path), SqliteStorageBackend)


def test_unknown_adapter_lists_available_ones(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="available: csv, sqlite"):
        StorageFactory().create("postgres", tmp_path)


def test_custom_backends_can_be_registered(tmp_path: Path) -> None:
    created: list[Path] = []

    def _build(data_dir: Path) -> StorageBackend:
        created.append(data_dir)
        return CsvStorageBackend(data_dir)

    factory = StorageFactory({"memory": _build})

    factory.create("memory", tmp_path)

    assert created == [tmp_path]
    assert factory.available == ("memory",)


def test_mutating_original_mapping_does_not_affect_factory(tmp_path: Path) -> None:
    backends: dict[str, BackendBuilder] = {"csv": CsvStorageBackend}
    factory = StorageFactory(backends)

    backends["other"] = CsvStorageBackend

    assert factory.available == ("csv",)
