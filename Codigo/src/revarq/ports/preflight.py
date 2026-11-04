"""Portas do Preflight: tudo o que toca a máquina, a rede ou o disco."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from revarq.domain.preflight.accounts import TokenIdentity

__all__ = [
    "AccountProbe",
    "DataDirLock",
    "PersistenceCheck",
    "RateLimits",
    "SmokeResult",
    "SmokeTest",
    "SystemResources",
]


@dataclass(frozen=True, slots=True)
class RateLimits:
    """Limites por recurso lidos de ``GET /rate_limit`` para um token."""

    graphql: int
    search: int
    core: int


@dataclass(frozen=True, slots=True)
class SmokeResult:
    persisted: int
    discarded: int


class AccountProbe(Protocol):
    def identify(self) -> Sequence[TokenIdentity]:
        """A conta de cada token (``viewer { login databaseId }``); erro de API levanta."""
        ...

    def rate_limits(self) -> Sequence[RateLimits]:
        """Os limites de cada token, na mesma ordem de ``identify``."""
        ...


class SystemResources(Protocol):
    def cpu_count(self) -> int: ...

    def free_disk_gb(self, path: Path) -> float: ...


class PersistenceCheck(Protocol):
    def run(self) -> str:
        """Escrita, leitura de volta, WAL, integridade e retomada em uma tabela descartável.

        Devolve um resumo; qualquer falha levanta.
        """
        ...


class DataDirLock(Protocol):
    def acquire(self) -> None:
        """Toma a trava exclusiva da pasta de dados; outra instância viva levanta."""
        ...

    def release(self) -> None: ...


class SmokeTest(Protocol):
    def run(self) -> SmokeResult:
        """1 repositório pequeno e seus PRs reais, gravados em banco temporário."""
        ...
