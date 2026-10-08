"""Lista os arquivos que diferem entre dois commits com ``git diff --name-only`` (G2, 5.4)."""

from pathlib import Path

from revarq.adapters.vcs.git.git_environment import NON_INTERACTIVE_GIT_ENV
from revarq.ports.command_runner import CommandRunner

__all__ = ["GitCommitDiffLister"]


class GitCommitDiffLister:
    """``git diff --name-only --no-renames -z pai merge``, sem tocar a rede.

    ``--no-lazy-fetch`` impede a busca de blobs: comparar só os nomes não precisa deles, e a
    etapa que usa este adaptador já trouxe os dois commits e as suas árvores no checkout.
    ``--no-renames`` lista o caminho antigo e o novo de uma renomeação, como o PR.
    """

    def __init__(self, runner: CommandRunner, git: str, timeout_seconds: float) -> None:
        self._runner = runner
        self._git = git
        self._timeout_seconds = timeout_seconds

    def changed_paths(self, repo_dir: Path, parent: str, merge: str) -> frozenset[str]:
        args = [
            self._git,
            "--no-lazy-fetch",
            "-C",
            str(repo_dir),
            "-c",
            "core.quotepath=false",
            "diff",
            "--name-only",
            "--no-renames",
            "-z",
            parent,
            merge,
        ]
        result = self._runner.run(args, repo_dir, self._timeout_seconds, NON_INTERACTIVE_GIT_ENV)
        return frozenset(path for path in result.stdout.split("\0") if path)
