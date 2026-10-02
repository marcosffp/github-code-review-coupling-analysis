from pathlib import Path

import pytest

from revarq.application.code_snapshot import CodeSnapshot
from revarq.application.snapshot_cache import SnapshotCache
from revarq.domain.errors import PermanentError
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from tests.fakes.contract_builders import repo, sha


class _Taker:
    def __init__(self, failing: frozenset[Sha] = frozenset()) -> None:
        self.calls: list[tuple[RepoId, Sha]] = []
        self._failing = failing

    def __call__(self, repo_id: RepoId, commit: Sha) -> CodeSnapshot:
        self.calls.append((repo_id, commit))
        if commit in self._failing:
            raise PermanentError(f"cannot take {commit}")
        return CodeSnapshot(Path(f"/work/{commit}"), (), ModuleLayout({}))


def test_takes_a_single_snapshot_per_sha() -> None:
    taker = _Taker()
    cache = SnapshotCache(taker)

    first = cache.get(repo(), sha("a"))
    second = cache.get(repo(), sha("a"))

    assert first is second
    assert taker.calls == [(repo(), sha("a"))]


def test_different_shas_take_different_snapshots() -> None:
    taker = _Taker()
    cache = SnapshotCache(taker)

    first = cache.get(repo(), sha("a"))
    second = cache.get(repo(), sha("b"))

    assert first.root != second.root
    assert taker.calls == [(repo(), sha("a")), (repo(), sha("b"))]


def test_the_same_sha_in_another_repository_is_taken_again() -> None:
    taker = _Taker()
    cache = SnapshotCache(taker)

    cache.get(repo("o/a"), sha("a"))
    cache.get(repo("o/b"), sha("a"))

    assert len(taker.calls) == 2


def test_a_failure_is_not_cached() -> None:
    taker = _Taker(failing=frozenset({sha("a")}))
    cache = SnapshotCache(taker)

    for _ in range(2):
        with pytest.raises(PermanentError):
            cache.get(repo(), sha("a"))

    assert len(taker.calls) == 2
