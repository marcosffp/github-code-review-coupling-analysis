from revarq.ports.storage import RecordReader, RecordWriter
from tests.fakes.in_memory_records import InMemoryRecords


def test_behaves_like_reader_and_writer() -> None:
    records = InMemoryRecords([1, 2, 3])
    reader: RecordReader[int] = records
    writer: RecordWriter[int] = records

    writer.replace_matching(lambda item: item >= 2, [9])

    assert reader.read_all() == [1, 9]


def test_overwrite_replaces_everything() -> None:
    records = InMemoryRecords([1])

    records.overwrite([5, 6])

    assert records.read_all() == [5, 6]


def test_read_all_returns_a_copy() -> None:
    records = InMemoryRecords([1])

    records.read_all().append(2)

    assert records.read_all() == [1]
