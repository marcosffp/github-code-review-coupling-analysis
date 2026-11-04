"""Decorator que repete falhas temporárias com backoff exponencial e jitter."""

import json
import random
from collections.abc import Callable
from typing import Final

from revarq.adapters.github.http.http_client import HttpClient
from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse
from revarq.domain.errors import ContractViolation, TransientError
from revarq.ports.clock import Sleeper

__all__ = ["RetryingClient"]

_HTTP_OK: Final = 200
_REQUEST_TIMEOUT_STATUS: Final = 408
_SERVER_ERROR_FLOOR: Final = 500
_MAX_EXPONENT: Final = 62  # evita overflow de float; o teto real é max_delay


def _is_retryable_status(status: int) -> bool:
    return status == _REQUEST_TIMEOUT_STATUS or status >= _SERVER_ERROR_FLOOR


def _is_valid_json(body: bytes) -> bool:
    try:
        json.loads(body)
    except ValueError:
        return False
    return True


class RetryingClient:
    """Seguro para várias threads: só guarda configuração imutável, e a tentativa
    corrente fica em variável local (o ``jitter`` padrão, ``random.random``, é seguro)."""

    def __init__(  # noqa: PLR0913, PLR0917 - assinatura definida pelo plano
        self,
        inner: HttpClient,
        sleeper: Sleeper,
        max_retries: int,
        base_delay: float = 2.0,
        max_delay: float = 60.0,
        jitter: Callable[[], float] = random.random,
    ) -> None:
        if max_retries < 0:
            raise ContractViolation(f"max_retries must be >= 0, got {max_retries}")
        if base_delay < 0 or max_delay < 0:
            raise ContractViolation("base_delay and max_delay must be >= 0")
        self._inner = inner
        self._sleeper = sleeper
        self._max_retries = max_retries
        self._base_delay = base_delay
        self._max_delay = max_delay
        self._jitter = jitter

    def send(self, request: HttpRequest) -> HttpResponse:
        attempt = 0
        while True:
            failure = self._try_once(request)
            if isinstance(failure, HttpResponse):
                return failure
            if attempt >= self._max_retries:
                raise failure
            self._sleeper.sleep(self._delay(attempt))
            attempt += 1

    def _try_once(self, request: HttpRequest) -> HttpResponse | TransientError:
        try:
            response = self._inner.send(request)
        except TransientError as error:
            return error
        if _is_retryable_status(response.status):
            return TransientError(f"HTTP {response.status} from {request.url}")
        if response.status == _HTTP_OK and not _is_valid_json(response.body):
            return TransientError(f"HTTP 200 with a body that is not valid JSON from {request.url}")
        return response

    def _delay(self, attempt: int) -> float:
        jitter = self._jitter()
        if not 0.0 <= jitter <= 1.0:
            raise ContractViolation(f"jitter must be within [0, 1], got {jitter}")
        exponent = min(attempt, _MAX_EXPONENT)
        # 2, 4 e 8 s vezes um fator em [0,5; 1,5] (documento v1.3, 3.9)
        return min(self._max_delay, self._base_delay * 2.0**exponent) * (0.5 + jitter)
