"""Decorator que espera a rede voltar em vez de falhar quando a máquina fica sem conexão."""

from collections.abc import Callable
from typing import Final

from revarq.adapters.github.http.http_client import HttpClient
from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse
from revarq.domain.errors import ContractViolation, NetworkUnreachable
from revarq.ports.clock import Sleeper

__all__ = ["OutageWaitingClient"]

_FIRST_WAIT: Final = 15.0
_MAX_WAIT: Final = 300.0
_NOTIFY_EVERY: Final = 10


class OutageWaitingClient:
    """Repete um pedido que falhou por falta de rede, esperando 15 s, 30 s, ... até 5 min.

    Wi-Fi que cai, computador que dorme e DNS fora do ar não são defeitos do pedido nem do
    código: abortar a etapa (ou marcar dezenas de repositórios como falha) obrigaria alguém a
    vigiar a máquina. Aqui a coleta fica parada e continua sozinha quando a rede volta.
    ``max_outage_seconds`` limita a espera de um mesmo pedido (0 desliga: o erro sobe na hora,
    como antes); passado o limite, o ``NetworkUnreachable`` original sobe. Segue o contrato do
    ``HttpClient``: seguro para várias threads, porque só guarda configuração imutável.
    """

    def __init__(
        self,
        inner: HttpClient,
        sleeper: Sleeper,
        max_outage_seconds: int,
        notify: Callable[[str], None] | None = None,
    ) -> None:
        if max_outage_seconds < 0:
            raise ContractViolation(f"max_outage_seconds must be >= 0, got {max_outage_seconds}")
        self._inner = inner
        self._sleeper = sleeper
        self._max_outage = float(max_outage_seconds)
        self._notify = notify

    def send(self, request: HttpRequest) -> HttpResponse:
        waited = 0.0
        attempt = 0
        while True:
            try:
                return self._inner.send(request)
            except NetworkUnreachable as error:
                delay = min(_MAX_WAIT, _FIRST_WAIT * 2.0**attempt)
                if waited + delay > self._max_outage:
                    raise
                self._announce(attempt, waited, error)
                self._sleeper.sleep(delay)
                waited += delay
                attempt += 1

    def _announce(self, attempt: int, waited: float, error: NetworkUnreachable) -> None:
        if self._notify is None or attempt % _NOTIFY_EVERY:
            return
        self._notify(
            f"network unreachable ({error}); waiting for the connection to come back "
            f"(already waited {waited:.0f}s of at most {self._max_outage:.0f}s)"
        )
