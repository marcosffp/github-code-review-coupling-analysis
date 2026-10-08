from datetime import UTC, datetime

import pytest

from revarq.domain.errors import RepositoryUnavailable
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.domain.models.sha import Sha
from revarq.domain.models.tag import Tag
from revarq.ports.pull_request_source import PullRequestSource
from revarq.ports.release_source import ReleaseSource
from revarq.ports.repository_info import RepositoryInfoSource
from revarq.ports.repository_search import RepositorySearch
from tests.fakes.builders import pull_request
from tests.fakes.fake_github import (
    FakePullRequestSource,
    FakeReleaseSource,
    FakeRepositoryInfo,
    FakeRepositorySearch,
)

_REPO = RepoId("psf", "requests")
_OTHER = RepoId("pallets", "flask")
_MISSING = RepoId("nobody", "nothing")


def _day(day: int) -> datetime:
    return datetime(2024, 1, day, tzinfo=UTC)


def _metadata(repo: RepoId) -> RepositoryMetadata:
    return RepositoryMetadata(
        repo_id=repo,
        primary_language="Python",
        stars=10,
        merged_pr_total=20,
        last_commit_at=_day(1),
        default_branch="main",
    )


def test_search_returns_results_of_the_language_up_to_the_limit() -> None:
    fake = FakeRepositorySearch({Language.PYTHON: [_REPO, _OTHER]})
    port: RepositorySearch = fake

    assert port.search(Language.PYTHON, 1000, 1) == (_REPO,)
    assert port.search(Language.PYTHON, 1000, 10) == (_REPO, _OTHER)


def test_search_of_unknown_language_is_empty_and_calls_are_counted() -> None:
    fake = FakeRepositorySearch({Language.PYTHON: [_REPO]})

    assert fake.search(Language.TYPESCRIPT, 1000, 5) == ()
    assert fake.calls == 1


def test_info_returns_metadata_and_merged_count() -> None:
    fake = FakeRepositoryInfo({_REPO: _metadata(_REPO)}, {_REPO: 7})
    port: RepositoryInfoSource = fake

    assert port.metadata(_REPO) == _metadata(_REPO)
    assert port.merged_pull_request_count(_REPO, _day(1)) == 7
    assert fake.calls == 2


def test_info_raises_permanent_error_for_unknown_repo() -> None:
    fake = FakeRepositoryInfo({}, {})

    with pytest.raises(RepositoryUnavailable, match="repository not found"):
        fake.metadata(_MISSING)
    with pytest.raises(RepositoryUnavailable, match="repository not found"):
        fake.merged_pull_request_count(_MISSING, _day(1))
    assert fake.calls == 2


def test_releases_return_tags_of_the_repo() -> None:
    tag = Tag("v1.0.0", Sha("a" * 40), _day(1))
    fake = FakeReleaseSource({_REPO: [tag]})
    port: ReleaseSource = fake

    assert port.tags(_REPO) == (tag,)
    assert fake.calls == 1


def test_releases_raise_permanent_error_for_unknown_repo() -> None:
    fake = FakeReleaseSource({})

    with pytest.raises(RepositoryUnavailable, match="repository not found"):
        fake.tags(_MISSING)
    assert fake.calls == 1


def test_pull_requests_are_filtered_by_interval_and_branch_and_ordered() -> None:
    before = pull_request(number=1, merged_at=_day(1))
    at_end = pull_request(number=3, merged_at=_day(10))
    inside = pull_request(number=2, merged_at=_day(5))
    other_branch = pull_request(number=4, merged_at=_day(6), base_branch="dev")
    unmerged = pull_request(number=5, merged_at=None)
    fake = FakePullRequestSource({_REPO: [at_end, other_branch, unmerged, inside, before]})
    port: PullRequestSource = fake

    found = port.merged_between(_REPO, "main", _day(1), _day(10))

    assert [pr.number for pr in found] == [2, 3]
    assert fake.calls == 1


def test_known_pull_requests_are_left_out_and_what_was_returned_is_recorded() -> None:
    first = pull_request(number=2, merged_at=_day(5))
    second = pull_request(number=3, merged_at=_day(6))
    fake = FakePullRequestSource({_REPO: [first, second]})

    found = fake.merged_between(_REPO, "main", _day(1), _day(10), known={2})

    assert [pr.number for pr in found] == [3]
    assert fake.requested == [(3,)]


def test_pull_requests_raise_permanent_error_for_unknown_repo() -> None:
    fake = FakePullRequestSource({})

    with pytest.raises(RepositoryUnavailable, match="repository not found"):
        fake.merged_between(_MISSING, "main", _day(1), _day(2))
    assert fake.calls == 1
