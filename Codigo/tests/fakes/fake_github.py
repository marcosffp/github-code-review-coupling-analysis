"""Fontes do GitHub em memória, que contam as chamadas."""

from collections.abc import Collection, Mapping, Sequence
from datetime import datetime

from revarq.domain.errors import RepositoryUnavailable
from revarq.domain.models.language import Language
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.domain.models.tag import Tag
from revarq.ports.search_tally import SearchTally

__all__ = [
    "FakePullRequestSource",
    "FakeReleaseSource",
    "FakeRepositoryInfo",
    "FakeRepositorySearch",
]

_NOT_FOUND = "repository not found"


def _require_known[T](source: Mapping[RepoId, T], repo: RepoId) -> T:
    if repo not in source:
        raise RepositoryUnavailable(_NOT_FOUND)
    return source[repo]


class FakeRepositorySearch:
    """Devolve a lista da linguagem até ``limit``; ``min_stars`` é ignorado."""

    def __init__(self, results: Mapping[Language, Sequence[RepoId]]) -> None:
        self._results = results
        self.calls = 0

    def search(self, language: Language, min_stars: int, limit: int) -> tuple[RepoId, ...]:
        self.calls += 1
        return tuple(self._results.get(language, ()))[:limit]


class FakeRepositoryInfo:
    def __init__(
        self,
        metadata: Mapping[RepoId, RepositoryMetadata],
        merged_counts: Mapping[RepoId, int],
    ) -> None:
        self._metadata = metadata
        self._merged_counts = merged_counts
        self.calls = 0

    def metadata(self, repo: RepoId) -> RepositoryMetadata:
        self.calls += 1
        return _require_known(self._metadata, repo)

    def merged_pull_request_count(self, repo: RepoId, since: datetime) -> int:
        self.calls += 1
        return _require_known(self._merged_counts, repo)


class FakeReleaseSource:
    def __init__(self, tags: Mapping[RepoId, Sequence[Tag]]) -> None:
        self._tags = tags
        self.calls = 0

    def tags(self, repo: RepoId) -> tuple[Tag, ...]:
        self.calls += 1
        return tuple(_require_known(self._tags, repo))


class FakePullRequestSource:
    """Devolve os PRs do período, sem os ``known``; ``requested`` guarda o que cada chamada deu.

    Com ``tally``, registra como uma busca real: um único subintervalo cujo total é o de todos
    os PRs do período, ``known`` inclusive (a busca os vê; só a coleta os pula).
    """

    def __init__(
        self, prs: Mapping[RepoId, Sequence[PullRequest]], tally: SearchTally | None = None
    ) -> None:
        self._prs = prs
        self._tally = tally
        self.calls = 0
        self.requested: list[tuple[int, ...]] = []

    def merged_between(
        self,
        repo: RepoId,
        base_branch: str,
        start: datetime,
        end: datetime,
        *,
        known: Collection[int] = (),
    ) -> tuple[PullRequest, ...]:
        self.calls += 1
        candidates = _require_known(self._prs, repo)
        inside = [
            pr
            for pr in candidates
            if _merged_in(pr, base_branch, start, end) and pr.number not in known
        ]
        found = tuple(sorted(inside, key=lambda pr: pr.number))
        self.requested.append(tuple(pr.number for pr in found))
        if self._tally is not None:
            searched = sum(1 for pr in candidates if _merged_in(pr, base_branch, start, end))
            self._tally.begin(repo)
            self._tally.record_search(repo, searched, at_cap=False)
        return found


def _merged_in(pr: PullRequest, base_branch: str, start: datetime, end: datetime) -> bool:
    return (
        pr.merged_at is not None and pr.base_branch == base_branch and start < pr.merged_at <= end
    )
