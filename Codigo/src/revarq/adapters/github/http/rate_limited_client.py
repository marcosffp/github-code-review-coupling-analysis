"""Decorator que autentica, controla o orçamento por token e recurso e espera o reset."""

from datetime import datetime, timedelta
from typing import Final
from urllib.parse import urlsplit

from revarq.adapters.github.http.http_client import HttpClient
from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse
from revarq.adapters.github.http.rate_limit_headers import (
    RateLimitStatus,
    has_rate_limited_error,
    is_rate_limited,
    is_secondary_message,
    is_secondary_rate_limit,
    rate_limit_status,
    retry_after_seconds,
)
from revarq.adapters.github.http.token_pool import MAX_FORBIDDEN_STRIKES, TokenPool, token_id
from revarq.domain.errors import (
    ConfigurationError,
    ContractViolation,
    TokenUnavailable,
    TransientError,
)
from revarq.ports.clock import Clock, Sleeper

__all__ = ["RateLimitedClient", "resource_for"]

_RESET_MARGIN: Final = timedelta(seconds=1)
_MIN_WAIT_SECONDS: Final = 1.0
_MAX_WAIT: Final = 3660.0  # 1 h + 1 min: a janela de reset mais longa do GitHub
_STALE_RESET_WAIT: Final = 60.0
_SERVER_ERROR_FLOOR: Final = 500
_SECONDARY_BASE_WAIT: Final = 60.0
_SECONDARY_MAX_WAIT: Final = 900.0
_UNAUTHORIZED: Final = 401
_FORBIDDEN: Final = 403
_HTTP_OK: Final = 200
_SEARCH_PREFIX: Final = "/search/"
_GRAPHQL_PATH: Final = "/graphql"


def resource_for(request: HttpRequest) -> str:
    """Balde de rate limit do GitHub a que o pedido pertence."""
    path = urlsplit(request.url).path
    if path.startswith(_SEARCH_PREFIX):
        return "search"
    if path == _GRAPHQL_PATH:
        return "graphql"
    return "core"


def _secondary_wait(consecutive: int) -> float:
    return min(_SECONDARY_MAX_WAIT, _SECONDARY_BASE_WAIT * 2.0 ** (consecutive - 1))


class _WaitBudget:
    """Conta as esperas de um pedido; zero significa esperar sem limite."""

    def __init__(self, max_waits: int) -> None:
        self._max_waits = max_waits
        self._spent = 0

    def spend(self) -> None:
        self._spent += 1
        if self._max_waits > 0 and self._spent > self._max_waits:
            raise TransientError(f"rate limit wait budget exhausted after {self._max_waits} waits")


class RateLimitedClient:
    """Seguro para várias threads: o estado mutável compartilhado vive no ``TokenPool``
    (com trava); cada ``send`` mantém só estado local e dorme fora de qualquer trava."""

    def __init__(  # noqa: PLR0913, PLR0917 - assinatura definida pelo plano
        self,
        inner: HttpClient,
        pool: TokenPool,
        clock: Clock,
        sleeper: Sleeper,
        floor: int,
        max_waits: int,
    ) -> None:
        if floor < 0 or max_waits < 0:
            raise ContractViolation("floor and max_waits must be >= 0")
        self._inner = inner
        self._pool = pool
        self._clock = clock
        self._sleeper = sleeper
        self._floor = floor
        self._max_waits = max_waits

    def send(self, request: HttpRequest) -> HttpResponse:
        if self._pool.is_bound():
            return self._send_on_lane(request)
        waits = _WaitBudget(self._max_waits)
        resource = resource_for(request)
        consecutive_secondary = 0
        while True:
            token = self._acquire_token(resource, waits)
            with self._pool.gate(token):
                # o orçamento pode ter acabado enquanto esta thread esperava o gate (ACH-15)
                if self._pool.ready_at(token, resource, self._floor, self._clock.now()) is not None:
                    continue
                response = self._inner.send(request.with_header("authorization", f"Bearer {token}"))
            status = self._record_budget(token, resource, response)
            if response.status == _UNAUTHORIZED:
                self._pool.disable(token, "credentials rejected (401)")
                if self._pool.any_live():
                    continue
                return response
            if not is_rate_limited(response):
                return response
            secondary = is_secondary_rate_limit(response) or is_secondary_message(response)
            consecutive_secondary = consecutive_secondary + 1 if secondary else 0
            delay = self._backoff(response, status, consecutive_secondary)
            if delay is not None:
                self._wait(delay, waits)

    def _send_on_lane(self, request: HttpRequest) -> HttpResponse:
        """Thread dedicada a uma pista: usa só o token dela e nunca espera nem troca por conta.

        Sem condição de atender, **não faz o pedido**: levanta ``TokenUnavailable`` e o
        coordenador devolve a unidade à fila. Quem decide o que fazer com o token (esfriar,
        desabilitar) é este método, olhando só o que a resposta realmente diz.
        """
        resource = resource_for(request)
        token = self._pool.bound_token()
        if token is None:
            raise TokenUnavailable("none", "every token of this lane is disabled", permanent=True)
        with self._pool.gate(token):
            # a leitura do orçamento é feita dentro do gate: a thread que esperou a vez vê a
            # resposta da anterior e não gasta um pedido numa conta já esgotada (ACH-15)
            ready = self._pool.ready_at(token, resource, self._floor, self._clock.now())
            if ready is not None:
                raise TokenUnavailable(token_id(token), f"{resource} budget not available", ready)
            response = self._inner.send(request.with_header("authorization", f"Bearer {token}"))
        self._pool.count_request(token)
        status = self._record_budget(token, resource, response)
        self._classify_on_lane(token, resource, response, status)
        return response

    def _classify_on_lane(
        self, token: str, resource: str, response: HttpResponse, status: RateLimitStatus | None
    ) -> None:
        """Distingue credencial, permissão, limite primário e secundário; o resto não é do token."""
        tid = token_id(token)
        if response.status == _UNAUTHORIZED:
            self._pool.disable(token, "credentials rejected (401)")
            raise TokenUnavailable(tid, "credentials rejected (401)", permanent=True)
        limited = is_rate_limited(response) or (
            response.status == _HTTP_OK and has_rate_limited_error(response)
        )
        if limited:
            self._pool.forbidden(token, hit=False)
            until, reason = self._cooldown(token, resource, response, status)
            self._pool.cool(token, until, reason)
            raise TokenUnavailable(tid, reason, until, after_request=True)
        if response.status == _FORBIDDEN:
            # sem cabeçalho de limite: é permissão, não cota. Não troca de conta para contornar
            if self._pool.forbidden(token, hit=True) >= MAX_FORBIDDEN_STRIKES:
                self._pool.disable(token, "insufficient permissions (repeated 403)")
                raise TokenUnavailable(tid, "insufficient permissions", permanent=True)
            return
        if response.status < _SERVER_ERROR_FLOOR:
            self._pool.forbidden(token, hit=False)
            self._pool.secondary_streak(token, hit=False)

    def _cooldown(
        self, token: str, resource: str, response: HttpResponse, status: RateLimitStatus | None
    ) -> tuple[datetime, str]:
        now = self._clock.now()
        retry_after = retry_after_seconds(response)
        if is_secondary_rate_limit(response) or is_secondary_message(response):
            streak = self._pool.secondary_streak(token, hit=True)
            delay = retry_after if retry_after is not None else _secondary_wait(streak)
            return now + timedelta(seconds=delay), "secondary rate limit"
        kind = "points" if resource == "graphql" else "requests"
        if retry_after is not None:
            return now + timedelta(seconds=retry_after), f"{resource} {kind} limit (retry-after)"
        if status is not None and status.reset_at > now:
            return status.reset_at + _RESET_MARGIN, f"{resource} {kind} limit exhausted"
        return now + timedelta(seconds=_STALE_RESET_WAIT), f"{resource} limit (reset unknown)"

    def _acquire_token(self, resource: str, waits: _WaitBudget) -> str:
        while True:
            if not self._pool.any_live():
                raise ConfigurationError("every GitHub token was rejected or disabled")
            token = self._pool.usable(self._floor, self._clock.now(), resource)
            if token is not None:
                return token
            self._wait(self._seconds_until_reset(resource), waits)

    def _seconds_until_reset(self, resource: str) -> float:
        reset = self._pool.earliest_reset(resource)
        if reset is None:
            return _MIN_WAIT_SECONDS
        remaining = (reset + _RESET_MARGIN - self._clock.now()).total_seconds()
        return max(_MIN_WAIT_SECONDS, remaining)

    def _record_budget(
        self, token: str, resource: str, response: HttpResponse
    ) -> RateLimitStatus | None:
        status = rate_limit_status(response)
        if status is not None:
            self._pool.record(token, resource, status.remaining, status.reset_at, status.limit)
        return status

    def _backoff(
        self, response: HttpResponse, status: RateLimitStatus | None, consecutive_secondary: int
    ) -> float | None:
        """Espera exigida por uma resposta limitada, ou None se bastar trocar de token."""
        retry_after = retry_after_seconds(response)
        if retry_after is not None:
            return retry_after
        if consecutive_secondary > 0:
            return _secondary_wait(consecutive_secondary)
        if status is not None and status.reset_at <= self._clock.now():
            return _STALE_RESET_WAIT
        return None

    def _wait(self, seconds: float, waits: _WaitBudget) -> None:
        if seconds > _MAX_WAIT:
            raise TransientError(f"implausible rate limit wait of {seconds:.0f}s")
        waits.spend()
        self._sleeper.sleep(seconds)
