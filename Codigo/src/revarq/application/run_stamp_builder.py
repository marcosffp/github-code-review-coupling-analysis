"""Monta o carimbo da execução: código, árvore, configuração e o id da coleta."""

import uuid
from collections.abc import Callable
from pathlib import Path

from revarq.domain.errors import ConfigurationError, PermanentError
from revarq.domain.models.run_stamp import UNKNOWN_STAMP, RunStamp
from revarq.ports.command_runner import CommandRunner

__all__ = ["build_run_stamp", "execution_id_in"]

_TIMEOUT_SECONDS = 15.0


def build_run_stamp(  # noqa: PLR0913, PLR0917 - cada insumo é uma entrada distinta do carimbo
    runner: CommandRunner,
    code_root: Path,
    git_executable: str,
    config_hash: str,
    execution_id: str,
    run_id: str,
) -> RunStamp:
    """O que não puder ser lido (fora de um repositório git, sem ``git``) vira ``desconhecida``
    e a árvore conta como não limpa; nunca derruba a execução."""
    commit = _git(runner, code_root, git_executable, "rev-parse", "HEAD")
    status = _git(runner, code_root, git_executable, "status", "--porcelain")
    return RunStamp(
        execution_id=execution_id,
        run_id=run_id,
        commit_revarq=commit or UNKNOWN_STAMP.commit_revarq,
        tree_clean=commit is not None and status == "",
        config_hash=config_hash or UNKNOWN_STAMP.config_hash,
    )


def execution_id_in(path: Path, new_id: Callable[[], str] = lambda: uuid.uuid4().hex) -> str:
    """O id da coleta inteira: criado na primeira execução e relido nas seguintes."""
    try:
        existing = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        existing = ""
    if existing:
        return existing
    created = new_id()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(created + "\n", encoding="utf-8")
    return created


def _git(runner: CommandRunner, root: Path, git: str, *args: str) -> str | None:
    try:
        return runner.run([git, *args], root, _TIMEOUT_SECONDS).stdout.strip()
    except (ConfigurationError, PermanentError):
        return None
