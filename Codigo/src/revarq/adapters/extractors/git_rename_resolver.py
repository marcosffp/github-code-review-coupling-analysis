"""Pares de renomeação entre dois commits, por ``git diff -M --name-status -z`` (Plano 11)."""

from pathlib import Path

from revarq.adapters.extractors.git_object_reader import GitObjectReader
from revarq.adapters.vcs.git.git_environment import NON_INTERACTIVE_GIT_ENV
from revarq.ports.command_runner import CommandRunner

__all__ = ["GitRenameResolver", "parse_name_status"]

_PAIRED = frozenset({"R", "C"})


class GitRenameResolver:
    """``git diff -M --name-status -z pai merge``: caminho novo -> caminho antigo.

    Usa o limiar padrão do git (50% de semelhança), então uma renomeação com mais da metade do
    conteúdo trocado aparece como remoção mais adição, e o git pode discordar do GitHub nesses
    casos. Os commits (e suas árvores) são garantidos antes, como faz a leitura de objetos. Para
    comparar o conteúdo de arquivos quase iguais, o git busca os blobs que faltam num clone
    parcial; renomeação exata não precisa deles.
    """

    def __init__(
        self, runner: CommandRunner, reader: GitObjectReader, git: str, timeout_seconds: float
    ) -> None:
        self._runner = runner
        self._reader = reader
        self._git = git
        self._timeout_seconds = timeout_seconds

    def renames(self, repo_dir: Path, parent: str, merge: str) -> dict[str, str]:
        self._reader.ensure_commits(repo_dir, [parent, merge])
        args = [
            self._git,
            "-C",
            str(repo_dir),
            "-c",
            "core.quotepath=false",
            "diff",
            "-M",
            "--name-status",
            "-z",
            parent,
            merge,
        ]
        result = self._runner.run(args, repo_dir, self._timeout_seconds, NON_INTERACTIVE_GIT_ENV)
        return parse_name_status(result.stdout)


def parse_name_status(output: str) -> dict[str, str]:
    """Pares novo -> antigo da saída ``-z``.

    ``R<n>`` e ``C<n>`` trazem o caminho antigo e o novo; os outros estados, um caminho só.
    """
    fields = [field for field in output.split("\0") if field]
    pairs: dict[str, str] = {}
    position = 0
    while position < len(fields):
        if fields[position][0] in _PAIRED and position + 2 < len(fields):
            pairs[fields[position + 2]] = fields[position + 1]
            position += 3
        else:
            position += 2
    return pairs
