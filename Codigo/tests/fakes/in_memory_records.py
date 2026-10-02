"""Fake em memória das portas RecordReader e RecordWriter."""

from collections.abc import Callable, Iterable

__all__ = ["InMemoryRecords"]


class InMemoryRecords[R]:
    def __init__(self, records: Iterable[R] = ()) -> None:
        self._records: list[R] = list(records)

    def read_all(self) -> list[R]:
        return list(self._records)

    def replace_matching(self, predicate: Callable[[R], bool], records: Iterable[R]) -> None:
        kept = [record for record in self._records if not predicate(record)]
        self._records = [*kept, *records]

    def overwrite(self, records: Iterable[R]) -> None:
        self._records = list(records)
