"""Índice do último snapshot, lido da tabela ``snapshots`` (tarefa 402)."""

from typing import Protocol

from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.ports.last_snapshot_index import LastSnapshot
from revarq.ports.storage import RecordReader

__all__ = ["SnapshotRow", "StorageSnapshotIndex"]


class SnapshotRow(Protocol):
    """O que se lê de uma linha de ``snapshots`` (``repo_id, janela, data_fim, sha``)."""

    @property
    def repo_id(self) -> RepoId: ...

    @property
    def window(self) -> int: ...

    @property
    def sha(self) -> Sha | None: ...


class StorageSnapshotIndex[R: SnapshotRow]:
    """O último snapshot é o da maior janela do repositório que tem commit (``sha`` preenchido)."""

    def __init__(self, snapshots: RecordReader[R]) -> None:
        self._snapshots = snapshots

    def last_snapshot(self, repo: RepoId) -> LastSnapshot | None:
        rows = [row for row in self._snapshots.read_all() if row.repo_id == repo]
        with_commit = [(row.window, row.sha) for row in rows if row.sha is not None]
        if not with_commit:
            return None
        window, sha = max(with_commit, key=lambda pair: pair[0])
        return LastSnapshot(window, sha)
