"""Executor de comandos externos baseado em ``subprocess``."""

import os
import signal
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from revarq.domain.errors import ConfigurationError, ContractViolation, PermanentError
from revarq.ports.command_runner import CommandResult

__all__ = ["SubprocessRunner", "merged_env", "stderr_tail"]

_STDERR_TAIL_LINES = 20

# Variáveis que prendem o git a um repositório específico. Herdadas do processo
# que chamou o pipeline (por exemplo um hook ou ``git rebase --exec``), fariam os
# comandos git do pipeline agirem sobre outro repositório.
_GIT_LOCATION_VARIABLES = frozenset(
    {
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "GIT_COMMON_DIR",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_NAMESPACE",
        "GIT_PREFIX",
    }
)


@dataclass(frozen=True, slots=True)
class _Completed:
    returncode: int
    stdout: str
    stderr: str


class SubprocessRunner:
    """Único ponto do pipeline que cria processos."""

    def run(
        self,
        args: Sequence[str],
        cwd: Path,
        timeout_seconds: float,
        env: Mapping[str, str] | None = None,
    ) -> CommandResult:
        if not args:
            raise ContractViolation("command arguments must not be empty")
        completed = self._execute(args, cwd, timeout_seconds, env)
        if completed.returncode != 0:
            tail = stderr_tail(completed.stderr)
            raise PermanentError(f"{args[0]} exited with {completed.returncode}: {tail}")
        return CommandResult(stdout=completed.stdout, stderr=completed.stderr)

    def _execute(
        self,
        args: Sequence[str],
        cwd: Path,
        timeout_seconds: float,
        env: Mapping[str, str] | None,
    ) -> _Completed:
        try:
            process = subprocess.Popen(
                list(args),
                cwd=cwd,
                env=merged_env(env),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                start_new_session=True,
            )
        except FileNotFoundError as error:
            raise ConfigurationError(f"executable not found: {args[0]}") from error
        return _finish(process, args[0], timeout_seconds)


def _finish(
    process: "subprocess.Popen[str]", executable: str, timeout_seconds: float
) -> _Completed:
    try:
        stdout, stderr = process.communicate(timeout=timeout_seconds)
    except subprocess.TimeoutExpired as error:
        _kill_group(process)
        process.communicate()
        raise PermanentError(f"{executable} timed out after {timeout_seconds}s") from error
    return _Completed(process.returncode, stdout, stderr)


def _kill_group(process: "subprocess.Popen[str]") -> None:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        process.kill()


def merged_env(env: Mapping[str, str] | None) -> dict[str, str]:
    """Ambiente herdado sem as variáveis de localização do git, com ``env`` por cima."""
    inherited = {
        name: value for name, value in os.environ.items() if name not in _GIT_LOCATION_VARIABLES
    }
    return {**inherited, **(env or {})}


def stderr_tail(stderr: str) -> str:
    return "\n".join(stderr.splitlines()[-_STDERR_TAIL_LINES:])
