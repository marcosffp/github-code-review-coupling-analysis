"""Mínimos e valores congelados que o Preflight confere (seção ``[preflight]``)."""

from dataclasses import dataclass
from pathlib import Path

from revarq.domain.errors import ConfigurationError

__all__ = ["PreflightSettings"]


@dataclass(frozen=True, slots=True)
class PreflightSettings:
    """Mínimos de máquina e valores congelados que o Preflight confere.

    ``expected_config_hash`` e ``expected_bots_hash`` (SHA-256 em hexadecimal) são os valores
    registrados no congelamento; vazios, o Preflight só os informa. ``smoke_repo`` é o
    repositório pequeno do teste de fumaça (``owner__name``); ``accounts_registry`` é o CSV
    compartilhado ``integrante,account_id`` com as contas de todos os integrantes.
    """

    min_cpu_count: int = 4
    min_free_disk_gb: float = 20.0
    required_node_major: int = 22
    expected_config_hash: str | None = None
    expected_bots_hash: str | None = None
    smoke_repo: str | None = None
    accounts_registry: Path | None = None

    def __post_init__(self) -> None:
        if self.min_cpu_count < 1:
            raise ConfigurationError("preflight.min_cpu_count must be at least 1")
        if self.min_free_disk_gb < 0:
            raise ConfigurationError("preflight.min_free_disk_gb must not be negative")
        if self.required_node_major < 1:
            raise ConfigurationError("preflight.required_node_major must be at least 1")
