"""Lista os arquivos de um commit com o mesmo leitor de objetos da extração local ao diff."""

from collections.abc import Collection
from pathlib import Path

from revarq.adapters.extractors.git_object_reader import GitObjectReader

__all__ = ["GitCommitFileLister"]


class GitCommitFileLister:
    """``git ls-tree -r`` do commit, sem tocar a rede (os objetos de árvore já vieram com o
    commit; veja ``GitObjectReader``)."""

    def __init__(self, reader: GitObjectReader) -> None:
        self._reader = reader

    def files(self, repo_dir: Path, commit: str) -> Collection[str]:
        return self._reader.tree(repo_dir, commit).keys()
