from collections.abc import Iterable

import pytest

from revarq.adapters.synchronized import SynchronizedRecordWriter
from tests.fakes.in_memory_records import InMemoryRecords


class _Appending(InMemoryRecords[int]):
    def __init__(self) -> None:
        super().__init__()
        self.appended: list[int] = []

    def append(self, records: Iterable[int]) -> None:
        self.appended.extend(records)


def test_optional_write_methods_exist_only_when_the_inner_writer_has_them() -> None:
    plain = SynchronizedRecordWriter(InMemoryRecords[int]())

    assert getattr(plain, "append", None) is None
    assert getattr(plain, "upsert", None) is None
    with pytest.raises(AttributeError):
        plain.anything_else  # noqa: B018


def test_append_goes_through_the_lock_with_materialized_records() -> None:
    inner = _Appending()
    writer = SynchronizedRecordWriter(inner)

    writer.append(number for number in (1, 2))

    assert inner.appended == [1, 2]
