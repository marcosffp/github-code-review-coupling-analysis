from pathlib import Path

import pytest

from revarq.adapters.storage.csv.csv_record_reader import CsvRecordReader
from revarq.adapters.storage.schemas.releases import RELEASES_SCHEMA
from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_index import ReleaseIndex

_HEADER = "repo_id,release_idx,tag,commit_sha,release_date\n"
_ROW = f"psf__requests,R0,v1.0,{'a' * 40},2024-01-01T00:00:00Z\n"


def test_missing_file_reads_as_empty(tmp_path: Path) -> None:
    assert CsvRecordReader(tmp_path / "none.csv", RELEASES_SCHEMA).read_all() == []


def test_header_only_reads_as_empty(tmp_path: Path) -> None:
    path = tmp_path / "releases_P1.csv"
    path.write_text(_HEADER, encoding="utf-8")

    assert CsvRecordReader(path, RELEASES_SCHEMA).read_all() == []


def test_reads_records(tmp_path: Path) -> None:
    path = tmp_path / "releases_P1.csv"
    path.write_text(_HEADER + _ROW, encoding="utf-8")

    [release] = CsvRecordReader(path, RELEASES_SCHEMA).read_all()

    assert release.release_index == ReleaseIndex(0)
    assert release.tag == "v1.0"


def test_rejects_unexpected_header(tmp_path: Path) -> None:
    path = tmp_path / "releases_P1.csv"
    path.write_text("repo_id,tag\n", encoding="utf-8")

    with pytest.raises(ContractViolation, match="header"):
        CsvRecordReader(path, RELEASES_SCHEMA).read_all()


def test_rejects_row_with_wrong_cell_count(tmp_path: Path) -> None:
    path = tmp_path / "releases_P1.csv"
    path.write_text(_HEADER + "psf__requests,R0\n", encoding="utf-8")

    with pytest.raises(ContractViolation, match=":2"):
        CsvRecordReader(path, RELEASES_SCHEMA).read_all()


def test_tolerates_utf8_bom(tmp_path: Path) -> None:
    path = tmp_path / "releases_P1.csv"
    path.write_bytes(b"\xef\xbb\xbf" + (_HEADER + _ROW).encode("utf-8"))

    assert len(CsvRecordReader(path, RELEASES_SCHEMA).read_all()) == 1
