from datetime import UTC, datetime

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha


def _release(release_date: datetime) -> ReleaseRecord:
    return ReleaseRecord(
        repo_id=RepoId("psf", "requests"),
        release_index=ReleaseIndex(0),
        tag="v2.31.0",
        commit_sha=Sha("a" * 40),
        release_date=release_date,
    )


def test_accepts_aware_release_date() -> None:
    release = _release(datetime(2024, 5, 1, tzinfo=UTC))

    assert release.tag == "v2.31.0"


def test_rejects_naive_release_date() -> None:
    with pytest.raises(ContractViolation, match="release_date"):
        _release(datetime(2024, 5, 1))  # noqa: DTZ001
