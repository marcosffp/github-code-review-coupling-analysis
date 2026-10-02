from collections.abc import Callable, Iterable

from revarq.ports.storage import RecordReader, RecordWriter


class _ListStorage:
    def __init__(self) -> None:
        self.items: list[int] = []

    def read_all(self) -> list[int]:
        return list(self.items)

    def replace_matching(self, predicate: Callable[[int], bool], records: Iterable[int]) -> None:
        self.items = [item for item in self.items if not predicate(item)] + list(records)

    def overwrite(self, records: Iterable[int]) -> None:
        self.items = list(records)


def test_structural_implementation_satisfies_ports() -> None:
    storage = _ListStorage()
    writer: RecordWriter[int] = storage
    reader: RecordReader[int] = storage

    writer.overwrite([1, 2, 3])
    writer.replace_matching(lambda item: item == 2, [20])

    assert reader.read_all() == [1, 3, 20]
