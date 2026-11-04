"""Trava exclusiva da pasta de dados: um arquivo ``.lock`` com o PID do dono."""

import os
from pathlib import Path

from revarq.domain.errors import ConfigurationError

__all__ = ["PidFileLock"]


class PidFileLock:
    """Cria ``.lock`` com ``O_EXCL``. Uma trava de processo morto é refeita; de vivo, recusada."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._path = directory / ".lock"
        self._held = False

    def acquire(self) -> None:
        self._directory.mkdir(parents=True, exist_ok=True)
        try:
            self._create()
        except FileExistsError:
            owner = self._owner()
            if owner is not None and _alive(owner):
                raise ConfigurationError(
                    f"another instance (pid {owner}) holds {self._path}"
                ) from None
            self._path.unlink(missing_ok=True)  # trava abandonada por um processo que morreu
            self._create()
        self._held = True

    def release(self) -> None:
        if self._held:
            self._path.unlink(missing_ok=True)
            self._held = False

    def _create(self) -> None:
        descriptor = os.open(self._path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(str(os.getpid()))

    def _owner(self) -> int | None:
        try:
            return int(self._path.read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            return None


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True
