"""Contabilidade das buscas em memória, segura para várias threads."""

import threading
from dataclasses import dataclass

from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.search_totals import SearchTotals

__all__ = ["InMemorySearchTally"]


@dataclass(slots=True)
class _Counters:
    issue_count_sum: int = 0
    edge_overlaps: int = 0
    searches_at_cap: int = 0
    anomalous_prs: int = 0

    def frozen(self) -> SearchTotals:
        return SearchTotals(
            self.issue_count_sum, self.edge_overlaps, self.searches_at_cap, self.anomalous_prs
        )


class InMemorySearchTally:
    """Uma única trava protege todos os repositórios; as seções críticas são só somas."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._by_repo: dict[RepoId, _Counters] = {}

    def begin(self, repo: RepoId) -> None:
        with self._lock:
            self._by_repo[repo] = _Counters()

    def record_search(self, repo: RepoId, issue_count: int, *, at_cap: bool) -> None:
        with self._lock:
            counters = self._counters(repo)
            counters.issue_count_sum += issue_count
            counters.searches_at_cap += 1 if at_cap else 0

    def record_edge_overlap(self, repo: RepoId) -> None:
        with self._lock:
            self._counters(repo).edge_overlaps += 1

    def record_anomaly(self, repo: RepoId) -> None:
        with self._lock:
            self._counters(repo).anomalous_prs += 1

    def totals(self, repo: RepoId) -> SearchTotals | None:
        with self._lock:
            counters = self._by_repo.get(repo)
            return None if counters is None else counters.frozen()

    def _counters(self, repo: RepoId) -> _Counters:
        return self._by_repo.setdefault(repo, _Counters())
