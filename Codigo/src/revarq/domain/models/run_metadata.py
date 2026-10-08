"""Metadados de execução (protocolo 7.11): o que identifica uma coleta, sem segredos."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType

from revarq.domain.models.invariants import require_non_blank, require_non_negative
from revarq.domain.models.timestamps import require_aware

__all__ = ["UNKNOWN", "FailedUnit", "HttpActivity", "RunEnvironment", "RunMetadata", "StageRun"]

UNKNOWN = "desconhecida"
"""Valor gravado quando o hash do código ou a versão de uma ferramenta não pôde ser obtido."""


@dataclass(frozen=True, slots=True)
class RunEnvironment:
    """O código e as ferramentas com que a execução rodou."""

    code_hash: str
    tools: Mapping[str, str]

    def __post_init__(self) -> None:
        require_non_blank(self.code_hash, "code_hash")
        object.__setattr__(self, "tools", MappingProxyType(dict(self.tools)))


@dataclass(frozen=True, slots=True)
class HttpActivity:
    """Contagem de requisições e de esperas da execução (as métricas HTTP do Plano 8)."""

    requests: int
    network_requests: int
    retry_waits: int
    rate_limit_waits: int
    rate_limit_wait_seconds: float

    def __post_init__(self) -> None:
        require_non_negative(self.requests, "requests")
        require_non_negative(self.network_requests, "network_requests")
        require_non_negative(self.retry_waits, "retry_waits")
        require_non_negative(self.rate_limit_waits, "rate_limit_waits")
        require_non_negative(self.rate_limit_wait_seconds, "rate_limit_wait_seconds")


@dataclass(frozen=True, slots=True)
class FailedUnit:
    unit: str
    reason: str | None


@dataclass(frozen=True, slots=True)
class StageRun:
    """Uma execução de etapa: quando, o uso do GitHub (``None`` se não usou) e o que falhou."""

    stage: str
    executed_at: datetime
    http: HttpActivity | None
    failed_units: tuple[FailedUnit, ...]

    def __post_init__(self) -> None:
        require_non_blank(self.stage, "stage")
        require_aware(self.executed_at, "executed_at")


@dataclass(frozen=True, slots=True)
class RunMetadata:
    """Tudo o que uma execução registra. ``token_env`` é o NOME da variável, nunca o valor."""

    environment: RunEnvironment
    seed: int
    token_env: str
    stage_run: StageRun

    def __post_init__(self) -> None:
        require_non_blank(self.token_env, "token_env")
