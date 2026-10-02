"""Memoização de snapshots dentro de uma unidade de trabalho."""

from collections.abc import Callable

from revarq.application.code_snapshot import CodeSnapshot
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha

__all__ = ["SnapshotCache"]


class SnapshotCache:
    """Evita refazer o checkout do mesmo SHA na mesma unidade.

    O cache vale para uma unidade: crie um novo a cada unidade, pois o checkout real
    mantém uma única pasta por repositório. Uma falha de ``take`` não fica guardada.
    """

    def __init__(self, take: Callable[[RepoId, Sha], CodeSnapshot]) -> None:
        self._take = take
        self._snapshots: dict[tuple[RepoId, Sha], CodeSnapshot] = {}

    def get(self, repo: RepoId, sha: Sha) -> CodeSnapshot:
        """Snapshot do commit; só chama ``take`` na primeira vez de cada par."""
        key = (repo, sha)
        if key not in self._snapshots:
            self._snapshots[key] = self._take(repo, sha)
        return self._snapshots[key]
