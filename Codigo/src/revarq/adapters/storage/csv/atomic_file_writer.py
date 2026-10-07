"""Escrita atômica de arquivos de texto (temporário + rename)."""

import os
import stat
import tempfile
from pathlib import Path

__all__ = ["AtomicFileWriter"]

_DEFAULT_MODE = 0o644


class AtomicFileWriter:
    """Sem estado, logo seguro para várias threads: ``mkstemp`` cria um temporário de
    nome único a cada chamada, então duas escritas no mesmo destino não colidem e
    ``os.replace`` deixa o conteúdo de uma delas, inteiro."""

    def write_text(self, path: Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
        )
        temporary = Path(temporary_name)
        try:
            self._fill(descriptor, content)
            temporary.chmod(self._target_mode(path))
            os.replace(temporary, path)  # noqa: PTH105
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise

    def _fill(self, descriptor: int, content: str) -> None:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())

    def _target_mode(self, path: Path) -> int:
        if path.exists():
            return stat.S_IMODE(path.stat().st_mode)
        return _DEFAULT_MODE
