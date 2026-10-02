from datetime import UTC, datetime
from typing import Any

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata


def _metadata(**overrides: Any) -> RepositoryMetadata:
    fields: dict[str, Any] = {
        "repo_id": RepoId("psf", "requests"),
        "primary_language": "Python",
        "stars": 100,
        "merged_pr_total": 50,
        "last_commit_at": datetime(2024, 1, 1, tzinfo=UTC),
        "default_branch": "main",
    }
    fields.update(overrides)
    return RepositoryMetadata(**fields)


def test_defaults() -> None:
    metadata = _metadata()

    assert metadata.is_fork is False
    assert metadata.is_archived is False
    assert metadata.is_mirror is False
    assert metadata.has_build_manifest is False
    assert metadata.description == ""
    assert metadata.topics == ()


def test_accepts_missing_primary_language() -> None:
    assert _metadata(primary_language=None).primary_language is None


def test_rejects_negative_stars() -> None:
    with pytest.raises(ContractViolation):
        _metadata(stars=-1)


def test_rejects_negative_merged_pr_total() -> None:
    with pytest.raises(ContractViolation):
        _metadata(merged_pr_total=-1)


def test_rejects_naive_last_commit_at() -> None:
    with pytest.raises(ContractViolation):
        _metadata(last_commit_at=datetime(2024, 1, 1))  # noqa: DTZ001


@pytest.mark.parametrize("branch", ["", "  "])
def test_rejects_blank_default_branch(branch: str) -> None:
    with pytest.raises(ContractViolation):
        _metadata(default_branch=branch)


def test_topics_given_as_list_become_tuple_and_object_is_hashable() -> None:
    metadata = _metadata(topics=["a", "b"])

    assert metadata.topics == ("a", "b")
    assert isinstance(hash(metadata), int)
