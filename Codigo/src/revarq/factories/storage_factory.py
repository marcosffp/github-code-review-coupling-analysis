"""Escolhe o backend de storage pelo nome configurado (strategy + factory)."""

from collections.abc import Callable, Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Final

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.sqlite.sqlite_storage_backend import SqliteStorageBackend
from revarq.domain.errors import ConfigurationError

__all__ = ["BackendBuilder", "StorageFactory"]

type BackendBuilder = Callable[[Path], StorageBackend]

_DEFAULT_BACKENDS: Final[Mapping[str, BackendBuilder]] = MappingProxyType(
    {"csv": CsvStorageBackend, "sqlite": SqliteStorageBackend}
)


class StorageFactory:
    def __init__(self, backends: Mapping[str, BackendBuilder] = _DEFAULT_BACKENDS) -> None:
        self._backends: Mapping[str, BackendBuilder] = MappingProxyType(dict(backends))

    @property
    def available(self) -> tuple[str, ...]:
        return tuple(sorted(self._backends))

    def create(self, adapter: str, data_dir: Path) -> StorageBackend:
        builder = self._backends.get(adapter)
        if builder is None:
            raise ConfigurationError(
                f"unknown storage adapter {adapter!r}; available: {', '.join(self.available)}"
            )
        return builder(data_dir)
