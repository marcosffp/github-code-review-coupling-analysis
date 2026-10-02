"""Portas de tempo: relógio e espera."""

from datetime import datetime
from typing import Protocol

__all__ = ["Clock", "Sleeper"]


class Clock(Protocol):
    def now(self) -> datetime:
        """Instante atual, sempre com fuso UTC."""
        ...


class Sleeper(Protocol):
    def sleep(self, seconds: float) -> None: ...
