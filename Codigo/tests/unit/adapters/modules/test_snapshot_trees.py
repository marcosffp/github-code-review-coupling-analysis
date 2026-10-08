from dataclasses import dataclass
from pathlib import Path

import pytest

from revarq.adapters.modules.checkout_snapshot_tree import CheckoutSnapshotTree
from revarq.adapters.modules.storage_snapshot_index import StorageSnapshotIndex
from revarq.domain.errors import PermanentError
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.ports.last_snapshot_index import LastSnapshot
from revarq.ports.snapshot_tree import SnapshotTree
from tests.fakes.in_memory_records import InMemoryRecords

_REPO = RepoId("acme", "lib")
_OTHER = RepoId("acme", "other")


@dataclass(frozen=True)
class _Row:
    """Linha de ``snapshots`` como a tarefa 402 a grava: repositório, janela e commit."""

    repo_id: RepoId
    window: int
    sha: Sha


class _Index:
    def __init__(self, found: LastSnapshot | None) -> None:
        self._found = found

    def last_snapshot(self, repo: RepoId) -> LastSnapshot | None:
        return self._found


class _Checkout:
    def __init__(self, root: Path, files: tuple[str, ...]) -> None:
        self.root = root
        self.files = files
        self.checked_out: list[tuple[RepoId, Sha]] = []

    def checkout(self, repo: RepoId, sha: Sha) -> Path:
        self.checked_out.append((repo, sha))
        return self.root

    def tracked_files(self, path: Path) -> tuple[str, ...]:
        assert path == self.root
        return self.files


def test_the_tree_is_the_checkout_of_the_last_snapshot(tmp_path: Path) -> None:
    sha = Sha("b" * 40)
    checkout = _Checkout(tmp_path, ("a.py", "b/c.py"))

    tree = CheckoutSnapshotTree(_Index(LastSnapshot(24, sha)), checkout).last_snapshot(_REPO)

    assert tree == SnapshotTree(24, sha, tmp_path, ("a.py", "b/c.py"))
    assert checkout.checked_out == [(_REPO, sha)]


def test_a_repository_without_snapshots_is_a_permanent_error(tmp_path: Path) -> None:
    checkout = _Checkout(tmp_path, ())

    with pytest.raises(PermanentError, match=r"acme__lib.*collect-snapshots"):
        CheckoutSnapshotTree(_Index(None), checkout).last_snapshot(_REPO)

    assert checkout.checked_out == []


def test_the_index_picks_the_highest_window_of_the_repository() -> None:
    rows = InMemoryRecords(
        [
            _Row(_REPO, 3, Sha("3" * 40)),
            _Row(_REPO, 24, Sha("a" * 40)),
            _Row(_REPO, 9, Sha("9" * 40)),
            _Row(_OTHER, 30, Sha("f" * 40)),
        ]
    )

    assert StorageSnapshotIndex(rows).last_snapshot(_REPO) == LastSnapshot(24, Sha("a" * 40))


def test_the_index_compares_windows_as_numbers_not_as_text() -> None:
    rows = InMemoryRecords([_Row(_REPO, 9, Sha("9" * 40)), _Row(_REPO, 10, Sha("1" * 40))])

    assert StorageSnapshotIndex(rows).last_snapshot(_REPO) == LastSnapshot(10, Sha("1" * 40))


def test_the_index_is_empty_for_an_unknown_repository() -> None:
    rows = InMemoryRecords([_Row(_OTHER, 1, Sha("1" * 40))])

    assert StorageSnapshotIndex(rows).last_snapshot(_REPO) is None
