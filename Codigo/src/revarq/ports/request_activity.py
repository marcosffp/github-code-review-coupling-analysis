"""Porta da atividade de rede da thread que chama: base do custo por etapa do funil."""

from dataclasses import dataclass
from typing import Protocol

__all__ = ["ActivitySnapshot", "RequestActivity"]


@dataclass(frozen=True, slots=True)
class ActivitySnapshot:
    """Pedidos que foram à rede (cache não conta), a espera de rate limit e as entidades
    descartadas e registradas (``logger.failure``), nesta thread."""

    graphql_requests: int = 0
    rest_requests: int = 0
    search_requests: int = 0
    rate_limit_wait_seconds: float = 0.0
    discarded: int = 0

    def minus(self, earlier: "ActivitySnapshot") -> "ActivitySnapshot":
        return ActivitySnapshot(
            self.graphql_requests - earlier.graphql_requests,
            self.rest_requests - earlier.rest_requests,
            self.search_requests - earlier.search_requests,
            self.rate_limit_wait_seconds - earlier.rate_limit_wait_seconds,
            self.discarded - earlier.discarded,
        )


class RequestActivity(Protocol):
    def snapshot(self) -> ActivitySnapshot:
        """Acumulado da thread que chama; a diferença entre duas leituras é o custo do trecho."""
        ...
