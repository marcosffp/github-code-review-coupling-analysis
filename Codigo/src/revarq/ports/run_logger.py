"""Porta de registro de eventos de uma execução."""

from typing import Protocol

__all__ = ["RunLogger"]


class RunLogger(Protocol):
    def info(self, message: str) -> None: ...

    def warning(self, message: str) -> None: ...

    def failure(self, unit: str, reason: str) -> None: ...
