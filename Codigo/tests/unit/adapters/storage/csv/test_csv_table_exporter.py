import csv
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.csv.atomic_file_writer import AtomicFileWriter
from revarq.adapters.storage.csv.csv_record_reader import CsvRecordReader
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.csv.csv_table_exporter import CsvTableExporter
from revarq.adapters.storage.schemas.pull_request_conversation_comments import (
    CONVERSATION_COMMENTS_SCHEMA,
)
from revarq.adapters.storage.sqlite.sqlite_storage_backend import SqliteStorageBackend
from revarq.domain.errors import ContractViolation
from revarq.domain.models.conversation_comment_record import ConversationCommentRecord
from tests.fakes.detail_builders import conversation_row

type _Factory = Callable[[Path], StorageBackend]

_SCHEMA = CONVERSATION_COMMENTS_SCHEMA
_FACTORIES: dict[str, _Factory] = {"csv": CsvStorageBackend, "sqlite": SqliteStorageBackend}
_HARD_BODIES = {
    "comma": "a, b, c",
    "quotes": 'he said "no", then "yes"',
    "newline": "line one\nline two\n",
    "windows": "line one\r\nline two\r\n",
    "lone-cr": "a\rb",
    "emoji": "ship it \U0001f680 ção 中文",
    "blank": "",
    "spaces": "  padded  \t",
    "megabyte": ('x, "y"\r\n' * 150_000)[: 1024 * 1024],
}


@pytest.fixture(params=sorted(_FACTORIES))
def backend(request: pytest.FixtureRequest, tmp_path: Path) -> StorageBackend:
    return _FACTORIES[request.param](tmp_path / "source")


def _comments() -> list[ConversationCommentRecord]:
    return [
        conversation_row(pr_id=index, comment_id=f"c{index}", body=body)
        for index, body in enumerate(_HARD_BODIES.values(), start=1)
    ]


def _exporter(
    backend: StorageBackend, target: Path, *, required: bool = True
) -> CsvTableExporter[ConversationCommentRecord]:
    return CsvTableExporter(
        backend.reader(_SCHEMA, "P1"), _SCHEMA, target, AtomicFileWriter(), required=required
    )


def _read_back(path: Path) -> list[ConversationCommentRecord]:
    return CsvRecordReader(path, _SCHEMA).read_all()


def test_the_exported_file_reads_back_as_the_stored_rows(
    backend: StorageBackend, tmp_path: Path
) -> None:
    records = _comments()
    backend.writer(_SCHEMA, "P1").overwrite(records)
    target = tmp_path / "out" / "comentarios_conversa_P1.csv"

    count = _exporter(backend, target).export()

    assert count == len(records)
    assert _read_back(target) == backend.reader(_SCHEMA, "P1").read_all()
    assert {r.body for r in _read_back(target)} == set(_HARD_BODIES.values())


def test_the_file_is_utf8_with_unix_line_endings_and_the_portuguese_header(
    backend: StorageBackend, tmp_path: Path
) -> None:
    backend.writer(_SCHEMA, "P1").overwrite([conversation_row(body="olá\nmundo\r\n!")])
    target = tmp_path / "x.csv"

    _exporter(backend, target).export()

    raw = target.read_bytes()
    text = raw.decode("utf-8")
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert text.splitlines()[0] == ",".join(_SCHEMA.header)
    assert "\r\n" in text  # só dentro do corpo entre aspas
    assert text.count("\r\n") == 1
    assert '"olá\nmundo\r\n!"' in text
    assert text.endswith("\n")


def test_rows_are_ordered_by_the_textual_key(backend: StorageBackend, tmp_path: Path) -> None:
    backend.writer(_SCHEMA, "P1").overwrite(
        [
            conversation_row(pr_id=pr, comment_id=comment)
            for pr, comment in [(2, "b"), (10, "a"), (2, "a")]
        ]
    )
    target = tmp_path / "x.csv"

    _exporter(backend, target).export()

    with target.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [(row["pr_id"], row["comentario_id"]) for row in rows] == [
        ("10", "a"),
        ("2", "a"),
        ("2", "b"),
    ]


def test_two_exports_are_byte_identical(backend: StorageBackend, tmp_path: Path) -> None:
    backend.writer(_SCHEMA, "P1").overwrite(_comments())

    _exporter(backend, tmp_path / "a.csv").export()
    _exporter(backend, tmp_path / "b.csv").export()

    assert (tmp_path / "a.csv").read_bytes() == (tmp_path / "b.csv").read_bytes()


def test_an_empty_table_exports_only_the_header(backend: StorageBackend, tmp_path: Path) -> None:
    target = tmp_path / "x.csv"

    count = _exporter(backend, target).export()

    assert count == 0
    assert target.read_text(encoding="utf-8") == ",".join(_SCHEMA.header) + "\n"


def test_an_optional_empty_table_writes_nothing(backend: StorageBackend, tmp_path: Path) -> None:
    target = tmp_path / "x.csv"

    assert _exporter(backend, target, required=False).export() is None
    assert not target.exists()


def test_an_optional_table_with_rows_is_written(backend: StorageBackend, tmp_path: Path) -> None:
    backend.writer(_SCHEMA, "P1").overwrite([conversation_row()])
    target = tmp_path / "x.csv"

    assert _exporter(backend, target, required=False).export() == 1
    assert target.exists()


def test_both_backends_export_the_same_bytes(tmp_path: Path) -> None:
    exported: dict[str, bytes] = {}
    for name, factory in _FACTORIES.items():
        backend = factory(tmp_path / name)
        backend.writer(_SCHEMA, "P1").overwrite(_comments())
        target = tmp_path / f"{name}.csv"
        _exporter(backend, target).export()
        exported[name] = target.read_bytes()

    assert exported["csv"] == exported["sqlite"]


def test_the_export_equals_what_the_csv_writer_would_have_written(tmp_path: Path) -> None:
    backend = CsvStorageBackend(tmp_path / "source")
    backend.writer(_SCHEMA, "P1").overwrite(_comments())
    target = tmp_path / "x.csv"

    _exporter(backend, target).export()

    stored = (tmp_path / "source" / _SCHEMA.folder / f"{_SCHEMA.name}_P1.csv").read_bytes()
    assert target.read_bytes() == stored


class _Unsorted:
    def __init__(self, records: list[ConversationCommentRecord]) -> None:
        self._records = records

    def read_all(self) -> list[ConversationCommentRecord]:
        return list(self._records)


def test_an_unsorted_source_is_sorted_in_the_export(tmp_path: Path) -> None:
    source = _Unsorted([conversation_row(comment_id="z"), conversation_row(comment_id="a")])
    target = tmp_path / "x.csv"

    CsvTableExporter(source, _SCHEMA, target, AtomicFileWriter(), required=True).export()

    assert [r.comment_id for r in _read_back(target)] == ["a", "z"]


def test_a_repeated_key_is_a_contract_violation_and_leaves_no_file(tmp_path: Path) -> None:
    record = conversation_row()
    source = _Unsorted([record, replace(record, body="other")])
    target = tmp_path / "x.csv"
    exporter = CsvTableExporter(source, _SCHEMA, target, AtomicFileWriter(), required=True)

    with pytest.raises(ContractViolation, match="duplicated keys"):
        exporter.export()

    assert not target.exists()


def test_a_failure_in_the_middle_keeps_the_previous_export(tmp_path: Path) -> None:
    target = tmp_path / "x.csv"
    target.write_text("previous\n", encoding="utf-8")
    broken = replace(conversation_row(comment_id="b"), author_association=None)
    object.__setattr__(broken, "author_login", None)
    source = _Unsorted([conversation_row(comment_id="a"), broken])

    with pytest.raises(ContractViolation, match="required"):
        CsvTableExporter(source, _SCHEMA, target, AtomicFileWriter(), required=True).export()

    assert target.read_text(encoding="utf-8") == "previous\n"
    assert [path.name for path in tmp_path.iterdir()] == ["x.csv"]
