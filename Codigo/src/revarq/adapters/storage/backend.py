"""Backend de storage: fábrica de leitores e escritores por schema."""

from typing import Protocol

from revarq.adapters.storage.schema import Schema
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["StorageBackend"]


class StorageBackend(Protocol):
    def reader[R](self, schema: Schema[R], suffix: str) -> RecordReader[R]: ...

    def writer[R](self, schema: Schema[R], suffix: str) -> RecordWriter[R]: ...
