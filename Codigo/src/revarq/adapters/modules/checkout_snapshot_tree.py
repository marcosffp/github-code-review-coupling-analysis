"""Árvore de arquivos do último snapshot, lida do checkout do commit do snapshot."""

from revarq.domain.errors import PermanentError
from revarq.domain.models.repo_id import RepoId
from revarq.ports.last_snapshot_index import LastSnapshotIndex
from revarq.ports.repository_checkout import RepositoryCheckout
from revarq.ports.snapshot_tree import SnapshotTree

__all__ = ["CheckoutSnapshotTree"]


class CheckoutSnapshotTree:
    """Acha o último snapshot no índice e lista os arquivos rastreados do seu commit."""

    def __init__(self, index: LastSnapshotIndex, checkout: RepositoryCheckout) -> None:
        self._index = index
        self._checkout = checkout

    def last_snapshot(self, repo: RepoId) -> SnapshotTree:
        last = self._index.last_snapshot(repo)
        if last is None:
            raise PermanentError(
                f"{repo.value}: no snapshot recorded; run revarq-collect-snapshots"
            )
        root = self._checkout.checkout(repo, last.sha)
        return SnapshotTree(last.window, last.sha, root, self._checkout.tracked_files(root))
