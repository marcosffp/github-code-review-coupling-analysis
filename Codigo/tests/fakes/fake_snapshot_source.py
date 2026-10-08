"""Fonte falsa do commit do branch padrão numa data, com histórico controlado."""

import threading
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime

from revarq.domain.errors import PermanentError
from revarq.domain.models.commit_point import CommitPoint
from revarq.domain.models.repo_id import RepoId

__all__ = ["FakeWindowCommitSource"]


class FakeWindowCommitSource:
    """Devolve o commit mais recente com data ``<= moment``; ``calls`` guarda cada consulta."""

    def __init__(
        self,
        histories: Mapping[RepoId, Sequence[CommitPoint]],
        *,
        failing: frozenset[RepoId] = frozenset(),
        on_call: Callable[[RepoId], None] | None = None,
    ) -> None:
        self._histories = histories
        self._failing = failing
        self._on_call = on_call
        self._lock = threading.Lock()
        self.calls: list[tuple[RepoId, datetime]] = []

    def last_commit_until(self, repo: RepoId, moment: datetime) -> CommitPoint | None:
        if self._on_call is not None:
            self._on_call(repo)
        with self._lock:
            self.calls.append((repo, moment))
        if repo in self._failing:
            raise PermanentError(f"{repo.value}: boom")
        eligible = [c for c in self._histories[repo] if c.committed_at <= moment]
        return max(eligible, key=lambda commit: commit.committed_at, default=None)
