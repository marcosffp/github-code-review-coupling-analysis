from datetime import UTC, datetime
from pathlib import Path

import pytest

from revarq.adapters.storage.csv.atomic_file_writer import AtomicFileWriter
from revarq.adapters.storage.csv.csv_record_reader import CsvRecordReader
from revarq.adapters.storage.csv.csv_record_writer import CsvRecordWriter
from revarq.adapters.storage.schemas.releases import RELEASES_SCHEMA
from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha


def _release(repo: str, position: int, tag: str = "v1") -> ReleaseRecord:
    return ReleaseRecord(
        repo_id=RepoId.parse(repo),
        release_index=ReleaseIndex(position),
        tag=tag,
        commit_sha=Sha("a" * 40),
        release_date=datetime(2024, 1, 1, tzinfo=UTC),
    )


def _writer(path: Path) -> CsvRecordWriter[ReleaseRecord]:
    return CsvRecordWriter(path, RELEASES_SCHEMA, AtomicFileWriter())


def test_overwrite_writes_header_and_sorted_rows(tmp_path: Path) -> None:
    path = tmp_path / "releases_P1.csv"

    _writer(path).overwrite([_release("b__b", 0), _release("a__a", 1), _release("a__a", 0)])

    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "repo_id,release_idx,tag,commit_sha,release_date"
    assert [line.split(",")[:2] for line in lines[1:]] == [
        ["a__a", "R0"],
        ["a__a", "R1"],
        ["b__b", "R0"],
    ]


def test_replace_matching_swaps_only_selected_records(tmp_path: Path) -> None:
    path = tmp_path / "releases_P1.csv"
    writer = _writer(path)
    writer.overwrite([_release("a__a", 0), _release("b__b", 0)])

    writer.replace_matching(
        lambda record: record.repo_id == RepoId.parse("a__a"), [_release("a__a", 0, tag="v2")]
    )

    tags = {(str(r.repo_id), r.tag) for r in CsvRecordReader(path, RELEASES_SCHEMA).read_all()}
    assert tags == {("a__a", "v2"), ("b__b", "v1")}


def test_replaying_same_unit_is_idempotent(tmp_path: Path) -> None:
    path = tmp_path / "releases_P1.csv"
    writer = _writer(path)
    writer.overwrite([_release("b__b", 0)])

    def _unit() -> None:
        writer.replace_matching(
            lambda record: record.repo_id == RepoId.parse("a__a"), [_release("a__a", 0)]
        )

    _unit()
    first = path.read_text(encoding="utf-8")
    _unit()

    assert path.read_text(encoding="utf-8") == first


def test_rejects_duplicated_keys(tmp_path: Path) -> None:
    with pytest.raises(ContractViolation, match="duplicated"):
        _writer(tmp_path / "x.csv").overwrite([_release("a__a", 0), _release("a__a", 0)])
