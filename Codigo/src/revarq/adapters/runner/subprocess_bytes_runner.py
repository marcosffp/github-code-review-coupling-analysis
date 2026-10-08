"""Executor de comandos externos com entrada e saída em bytes, baseado em ``subprocess``."""

import os
import signal
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from revarq.adapters.runner.subprocess_runner import merged_env, stderr_tail
from revarq.domain.errors import ConfigurationError, ContractViolation, PermanentError

__all__ = ["SubprocessBytesRunner"]


class SubprocessBytesRunner:
    """Mesmas garantias do ``SubprocessRunner`` (grupo de processos, ambiente sem as
    variáveis de localização do git, timeout), mas a entrada é enviada de uma vez e a
    saída volta sem decodificar, para que os tamanhos do protocolo do git sejam em bytes.
    """

    def run(
        self,
        args: Sequence[str],
        cwd: Path,
        timeout_seconds: float,
        stdin: bytes,
        env: Mapping[str, str] | None = None,
    ) -> bytes:
        if not args:
            raise ContractViolation("command arguments must not be empty")
        try:
            process = subprocess.Popen(
                list(args),
                cwd=cwd,
                env=merged_env(env),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,
            )
        except FileNotFoundError as error:
            raise ConfigurationError(f"executable not found: {args[0]}") from error
        stdout, stderr = _communicate(process, args[0], stdin, timeout_seconds)
        if process.returncode != 0:
            tail = stderr_tail(stderr.decode("utf-8", errors="replace"))
            raise PermanentError(f"{args[0]} exited with {process.returncode}: {tail}")
        return stdout


def _communicate(
    process: "subprocess.Popen[Any]", executable: str, stdin: bytes, timeout_seconds: float
) -> tuple[bytes, bytes]:
    try:
        return process.communicate(stdin, timeout=timeout_seconds)
    except subprocess.TimeoutExpired as error:
        _kill_group(process)
        process.communicate()
        raise PermanentError(f"{executable} timed out after {timeout_seconds}s") from error


def _kill_group(process: "subprocess.Popen[Any]") -> None:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        process.kill()
