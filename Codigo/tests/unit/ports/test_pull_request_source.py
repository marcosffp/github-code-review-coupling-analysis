from collections.abc import Collection
from datetime import UTC, datetime

from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId
from revarq.ports.pull_request_source import PullRequestSource

_START = datetime(2025, 1, 1, tzinfo=UTC)
_END = datetime(2025, 2, 1, tzinfo=UTC)


class _StubPullRequests:
    def __init__(self) -> None:
        self.calls: list[tuple[str, datetime, datetime]] = []

    def merged_between(
        self,
        repo: RepoId,
        base_branch: str,
        start: datetime,
        end: datetime,
        *,
        known: Collection[int] = (),
    ) -> tuple[PullRequest, ...]:
        self.calls.append((base_branch, start, end))
        return (
            PullRequest(
                number=1,
                title="t",
                author=None,
                created_at=_START,
                merged_at=_END,
                base_branch=base_branch,
                merge_commit_sha=None,
                parent_sha=None,
            ),
        )


def test_structural_implementation_satisfies_port() -> None:
    stub = _StubPullRequests()
    source: PullRequestSource = stub

    result = source.merged_between(RepoId("a", "b"), "main", _START, _END)

    assert [pr.number for pr in result] == [1]
    assert stub.calls == [("main", _START, _END)]
