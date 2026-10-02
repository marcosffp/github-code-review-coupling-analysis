from datetime import UTC, datetime

from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.tag import Tag
from revarq.ports.release_source import ReleaseSource


class _StubReleases:
    def tags(self, repo: RepoId) -> tuple[Tag, ...]:
        return (Tag("v1", Sha("a" * 40), datetime(2026, 1, 1, tzinfo=UTC)),)


def test_structural_implementation_satisfies_port() -> None:
    source: ReleaseSource = _StubReleases()

    tags = source.tags(RepoId("a", "b"))

    assert [tag.name for tag in tags] == ["v1"]
