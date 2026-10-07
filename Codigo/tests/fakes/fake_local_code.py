"""Checkout, extrator e detector de módulos em memória, que registram as chamadas."""

import threading
from collections.abc import Mapping, Sequence
from pathlib import Path

from revarq.domain.errors import PermanentError
from revarq.domain.models.extraction import Extraction
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.invariants import require_relative_path
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha

__all__ = ["FakeCheckout", "FakeExtractor", "FakeLayoutDetector"]

_UNKNOWN_CHECKOUT = "unknown checkout"


def _require_known_root[T](source: Mapping[Path, T], root: Path) -> T:
    if root not in source:
        raise PermanentError(f"{_UNKNOWN_CHECKOUT}: {root}")
    return source[root]


class FakeCheckout:
    """Seguro para várias threads (uma trava), como o real é para repositórios distintos."""

    def __init__(self, files: Mapping[tuple[RepoId, Sha], Sequence[str]]) -> None:
        for paths in files.values():
            for path in paths:
                require_relative_path(path, "tracked file")
        self._files = files
        self._checked_out: dict[Path, tuple[str, ...]] = {}
        self._lock = threading.Lock()
        self.calls: list[tuple[RepoId, Sha]] = []

    def checkout(self, repo: RepoId, sha: Sha) -> Path:
        with self._lock:
            self.calls.append((repo, sha))
            if (repo, sha) not in self._files:
                raise PermanentError(f"unknown commit {sha} in {repo}")
            self._invalidate_earlier_paths(repo)
            path = Path(f"/fake/{repo}/{sha}")
            self._checked_out[path] = tuple(sorted(self._files[(repo, sha)]))
            return path

    def _invalidate_earlier_paths(self, repo: RepoId) -> None:
        """Como o adaptador real, mantém uma única pasta por repositório."""
        prefix = Path("/fake") / str(repo)
        for path in [path for path in self._checked_out if path.parent == prefix]:
            del self._checked_out[path]

    def tracked_files(self, path: Path) -> tuple[str, ...]:
        with self._lock:
            return _require_known_root(self._checked_out, path)


class FakeExtractor:
    def __init__(
        self,
        edges: Mapping[Path, Sequence[FileEdge]],
        tool: str = "fake 1.0",
        failures: Mapping[Path, Exception] | None = None,
    ) -> None:
        self._edges = edges
        self._tool = tool
        self._failures = failures or {}
        self.calls: list[tuple[Path, tuple[str, ...]]] = []

    def extract(self, root: Path, files: tuple[str, ...]) -> Extraction:
        self.calls.append((root, files))
        if root in self._failures:
            raise self._failures[root]
        return Extraction(self._tool, tuple(_require_known_root(self._edges, root)))


class FakeLayoutDetector:
    def __init__(self, layouts: Mapping[Path, ModuleLayout]) -> None:
        self._layouts = layouts
        self.calls: list[tuple[Path, tuple[str, ...]]] = []

    def detect(self, root: Path, files: tuple[str, ...]) -> ModuleLayout:
        self.calls.append((root, files))
        return _require_known_root(self._layouts, root)
