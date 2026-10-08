from datetime import UTC, datetime

from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.ports.repository_info import RepositoryInfoSource

_NOW = datetime(2026, 1, 1, tzinfo=UTC)


class _StubInfo:
    def __init__(self) -> None:
        self.since_values: list[datetime] = []

    def metadata(self, repo: RepoId) -> RepositoryMetadata:
        return RepositoryMetadata(
            repo_id=repo,
            primary_language="Python",
            stars=10,
            merged_pr_total=3,
            last_commit_at=_NOW,
            default_branch="main",
        )

    def merged_pull_request_count(self, repo: RepoId, since: datetime) -> int:
        self.since_values.append(since)
        return 5


def test_structural_implementation_satisfies_port() -> None:
    stub = _StubInfo()
    source: RepositoryInfoSource = stub
    repo = RepoId("a", "b")

    assert source.metadata(repo).repo_id == repo
    assert source.merged_pull_request_count(repo, _NOW) == 5
    assert stub.since_values == [_NOW]
