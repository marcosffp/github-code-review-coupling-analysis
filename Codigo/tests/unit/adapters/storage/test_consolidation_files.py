from pathlib import Path

from revarq.adapters.storage.consolidation_files import consolidation_file
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.domain.models.member import Member
from tests.fakes.contract_builders import pull_request_record, repo


def test_reads_each_member_file_and_writes_the_target(tmp_path: Path) -> None:
    backend = CsvStorageBackend(tmp_path)
    record = pull_request_record(4, "a/b")
    backend.writer(PULL_REQUESTS_SCHEMA, "P2").overwrite([record])

    file = consolidation_file(backend, PULL_REQUESTS_SCHEMA, "consolidado")

    assert file.name == "pr_dados"
    assert file.read_member(Member.P2).read_all() == [record]
    assert file.read_member(Member.P1).read_all() == []
    assert file.key_of(record) == ("a__b", "4")
    assert file.repo_of(record) == repo("a/b")
    file.target.overwrite([record])
    assert backend.reader(PULL_REQUESTS_SCHEMA, "consolidado").read_all() == [record]
