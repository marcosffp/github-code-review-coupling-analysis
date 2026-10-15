"""Logger de execução que grava em arquivo de texto."""

from pathlib import Path

from revarq.domain.models.timestamps import to_utc_iso
from revarq.ports.clock import Clock

__all__ = ["FileRunLogger"]


class FileRunLogger:
    def __init__(self, path: Path, clock: Clock) -> None:
        self._path = path
        self._clock = clock

    def info(self, message: str) -> None:
        self._append("INFO", message)

    def warning(self, message: str) -> None:
        self._append("WARNING", message)

    def failure(self, unit: str, reason: str) -> None:
        self._append("FAILURE", f"{unit}: {reason}")

    def timing(self, stage: str, unit: str, status: str, seconds: float) -> None:
        self._append("TIMING", f"{stage}:{unit}: {status} after {seconds:.3f}s")

    def _append(self, level: str, message: str) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(f"{to_utc_iso(self._clock.now())} {level} {_single_line(message)}\n")


def _single_line(message: str) -> str:
    return message.replace("\n", "\\n").replace("\r", "\\r")
