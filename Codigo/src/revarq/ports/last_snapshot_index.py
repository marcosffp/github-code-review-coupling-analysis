"""Porta do índice de snapshots: qual é o último de cada repositório."""

from dataclasses import dataclass
from typing import Protocol

from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha

__all__ = ["LastSnapshot", "LastSnapshotIndex"]


@dataclass(frozen=True, slots=True)
class LastSnapshot:
    window: int
    sha: Sha


class LastSnapshotIndex(Protocol):
    def last_snapshot(self, repo: RepoId) -> LastSnapshot | None:
        """Janela e commit do último snapshot do repositório, ou ``None`` se não há nenhum."""
        ...
