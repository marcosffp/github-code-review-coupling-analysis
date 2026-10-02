from datetime import UTC, datetime

from revarq.adapters.storage.schemas.releases import RELEASES_SCHEMA
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha


def test_header_matches_data_contract() -> None:
    assert RELEASES_SCHEMA.header == ("repo_id", "release_idx", "tag", "commit_sha", "release_date")
    assert RELEASES_SCHEMA.key == ("repo_id", "release_idx")
    assert (RELEASES_SCHEMA.name, RELEASES_SCHEMA.folder) == ("releases", "dados")


def test_round_trip() -> None:
    record = ReleaseRecord(
        repo_id=RepoId("psf", "requests"),
        release_index=ReleaseIndex(5),
        tag="v2.32.0",
        commit_sha=Sha("c" * 40),
        release_date=datetime(2024, 5, 20, 12, 0, tzinfo=UTC),
    )

    row = RELEASES_SCHEMA.encode(record)

    assert row["release_idx"] == "R5"
    assert row["release_date"] == "2024-05-20T12:00:00Z"
    assert RELEASES_SCHEMA.decode(row) == record
