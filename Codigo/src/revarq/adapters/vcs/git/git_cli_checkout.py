"""Acesso local ao código de um SHA usando a CLI do git."""

from collections.abc import Callable
from pathlib import Path

from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.models.invariants import require_relative_path
from revarq.domain.models.repo_id import RepoId
from revarq.ports.command_runner import CommandRunner

__all__ = ["GitCliCheckout"]

_NON_INTERACTIVE_ENV = {"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}


def _github_clone_url(repo: RepoId) -> str:
    return f"https://github.com/{repo.full_name}.git"


class GitCliCheckout:
    """Clones parciais reaproveitados e checkout destacado, via CLI do git.

    Assume um único escritor por pasta de repositório, que é como o pipeline roda
    hoje. Fazer checkout de um SHA novo exige rede, porque os blobs são buscados
    sob demanda (clone parcial).
    """

    def __init__(
        self,
        runner: CommandRunner,
        work_dir: Path,
        git: str,
        timeout_seconds: float,
        clone_url: Callable[[RepoId], str] = _github_clone_url,
    ) -> None:
        self._runner = runner
        self._work_dir = work_dir.resolve()
        self._git = git
        self._timeout_seconds = timeout_seconds
        self._clone_url = clone_url

    def tracked_files(self, path: Path) -> tuple[str, ...]:
        result = self._runner.run(
            [self._git, "-C", str(path), "ls-files", "-z"],
            path,
            self._timeout_seconds,
            _NON_INTERACTIVE_ENV,
        )
        files = sorted(entry for entry in result.stdout.split("\0") if entry)
        for file in files:
            self._require_canonical(file)
        return tuple(files)

    def _require_canonical(self, file: str) -> None:
        try:
            require_relative_path(file, "tracked file path")
        except ContractViolation as error:
            raise PermanentError(f"git listed an invalid tracked path: {file!r}") from error
