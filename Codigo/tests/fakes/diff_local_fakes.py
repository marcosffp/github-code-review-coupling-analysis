"""Peças falsas do gate da extração local ao diff: checkout real, extração completa de referência.

O checkout faz ``git checkout`` de verdade num repositório em ``tmp_path`` (sem rede), e a
"extração completa" é a de ``full_extraction`` (todos os arquivos do commit, com os resolvedores
do domínio) no lugar do grimp e do dependency-cruiser, que os testes não rodam.
"""

import subprocess
from collections.abc import Callable, Mapping
from pathlib import Path

from revarq.adapters.extractors.ts_import_lister import ImportLister
from revarq.domain.errors import PermanentError
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.frozen_layout import FrozenLayout
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.snapshot_extraction import SnapshotExtraction
from tests.fakes.full_extraction import full_out_edges
from tests.fakes.git_repository import git

__all__ = ["EdgeTransform", "ReferenceSnapshotExtractor", "StaticLayouts", "WorkTreeCheckout"]

type EdgeTransform = Callable[[str, set[FileEdge]], set[FileEdge]]


class WorkTreeCheckout:
    """``RepositoryCheckout`` que faz o checkout do SHA no repositório de cada ``RepoId``."""

    def __init__(self, roots: Mapping[RepoId, Path]) -> None:
        self._roots = dict(roots)
        self.checked_out: list[tuple[RepoId, str]] = []

    def checkout(self, repo: RepoId, sha: Sha) -> Path:
        root = self._roots[repo]
        self.checked_out.append((repo, sha.value))
        try:
            git(root, "checkout", "-q", "--force", "--detach", sha.value)
        except subprocess.CalledProcessError as error:
            raise PermanentError(f"{repo.value}: unknown commit {sha.value}") from error
        return root

    def tracked_files(self, path: Path) -> tuple[str, ...]:
        return tuple(sorted(git(path, "ls-files").splitlines()))


class ReferenceSnapshotExtractor:
    """``SnapshotExtractor`` que extrai todos os arquivos do commit em ``HEAD``.

    ``transform`` troca o conjunto de arestas de um commit antes de devolvê-lo (para simular uma
    ferramenta que enxerga a mais, a menos ou outra coisa).
    """

    def __init__(self, lister: ImportLister, transform: EdgeTransform | None = None) -> None:
        self._lister = lister
        self._transform = transform
        self.commits: list[str] = []

    def extract(self, root: Path, files: tuple[str, ...]) -> SnapshotExtraction:
        commit = git(root, "rev-parse", "HEAD")
        self.commits.append(commit)
        per_file = full_out_edges(root, commit, self._lister)
        edges = {edge for out in per_file.values() for edge in out.edges()}
        if self._transform is not None:
            edges = self._transform(commit, edges)
        return SnapshotExtraction("reference", tuple(edges), ())


class StaticLayouts:
    """``FrozenLayoutSource`` com um layout por repositório."""

    def __init__(self, layouts: Mapping[RepoId, FrozenLayout]) -> None:
        self._layouts = dict(layouts)

    def layout_of(self, repo: RepoId, language: Language) -> FrozenLayout:
        layout = self._layouts.get(repo)
        if layout is None:
            raise PermanentError(f"{repo.value}: no frozen module layout recorded")
        return layout
