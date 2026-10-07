"""Acesso local ao código de um SHA usando a CLI do git."""

import os
import shutil
from collections.abc import Callable
from pathlib import Path

from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.models.invariants import require_relative_path
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.ports.command_runner import CommandRunner

__all__ = ["GitCliCheckout"]

# O pipeline só lê repositórios públicos por HTTPS. Ignorar a configuração do usuário evita que
# ``url.<base>.insteadOf`` troque HTTPS por SSH, pois o GitHub derruba conexões SSH simultâneas.
_NON_INTERACTIVE_ENV = {
    "GIT_TERMINAL_PROMPT": "0",
    "GCM_INTERACTIVE": "never",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}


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

    def checkout(self, repo: RepoId, sha: Sha) -> Path:
        target = self._work_dir / repo.value
        if not (target / ".git").exists():
            self._clone(repo, target)
        self._ensure_commit(target, sha)
        self._git_in(target, "checkout", "--force", "--detach", sha.value)
        self._git_in(target, "clean", "-ffdx")
        return target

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

    def _clone(self, repo: RepoId, target: Path) -> None:
        partial = target.with_name(f"{target.name}.partial")
        self._remove_directory(target)
        self._remove_directory(partial)
        self._work_dir.mkdir(parents=True, exist_ok=True)
        self._runner.run(
            [
                self._git,
                "clone",
                "--filter=blob:none",
                "--no-checkout",
                self._clone_url(repo),
                str(partial),
            ],
            self._work_dir,
            self._timeout_seconds,
            _NON_INTERACTIVE_ENV,
        )
        partial.rename(target)

    def _remove_directory(self, directory: Path) -> None:
        if not directory.exists() and not directory.is_symlink():
            return
        if directory.is_symlink() or not directory.resolve().is_relative_to(self._work_dir):
            raise PermanentError(f"refusing to remove {directory}: outside the work directory")
        shutil.rmtree(directory)

    def _ensure_commit(self, target: Path, sha: Sha) -> None:
        try:
            self._git_in(target, "cat-file", "-e", f"{sha.value}^{{commit}}", lazy_fetch=False)
        except PermanentError:
            self._git_in(target, "fetch", "origin", sha.value)

    def _git_in(self, target: Path, *args: str, lazy_fetch: bool = True) -> None:
        options = [] if lazy_fetch else ["--no-lazy-fetch"]
        self._runner.run(
            [self._git, *options, "-C", str(target), *args],
            target,
            self._timeout_seconds,
            _NON_INTERACTIVE_ENV,
        )

    def _require_canonical(self, file: str) -> None:
        try:
            require_relative_path(file, "tracked file path")
        except ContractViolation as error:
            raise PermanentError(f"git listed an invalid tracked path: {file!r}") from error
