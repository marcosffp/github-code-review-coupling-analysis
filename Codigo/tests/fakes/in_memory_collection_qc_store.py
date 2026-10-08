"""Fake em memória da porta ``CollectionQcStore``."""

import threading

from revarq.domain.models.collection_qc_record import CollectionQcRecord

__all__ = ["InMemoryCollectionQcStore"]


class InMemoryCollectionQcStore:
    def __init__(self, records: list[CollectionQcRecord] | None = None) -> None:
        self._lock = threading.Lock()
        self._by_repo = {record.repo_id.value: record for record in records or []}

    def save(self, record: CollectionQcRecord) -> None:
        with self._lock:
            self._by_repo[record.repo_id.value] = record

    def read_all(self) -> list[CollectionQcRecord]:
        with self._lock:
            return [self._by_repo[name] for name in sorted(self._by_repo)]
