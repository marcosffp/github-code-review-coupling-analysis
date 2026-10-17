"""Monta a cadeia de clientes HTTP do GitHub (decorators na ordem do design)."""

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

import httpx

from revarq.adapters.github.http.caching_client import CachingClient
from revarq.adapters.github.http.counting_client import CountingClient
from revarq.adapters.github.http.http_client import HttpClient
from revarq.adapters.github.http.http_metrics import HttpMetrics
from revarq.adapters.github.http.http_transport import HttpTransport
from revarq.adapters.github.http.metered_client import MeteredClient
from revarq.adapters.github.http.outage_waiting_client import OutageWaitingClient
from revarq.adapters.github.http.rate_limited_client import RateLimitedClient
from revarq.adapters.github.http.raw_response_archive import RawResponseArchive
from revarq.adapters.github.http.retrying_client import RetryingClient
from revarq.adapters.github.http.thread_activity import ThreadActivity
from revarq.adapters.github.http.token_pool import TokenPool
from revarq.adapters.system.metered_sleeper import MeteredSleeper
from revarq.config.github_config import GitHubConfig
from revarq.domain.errors import ConfigurationError
from revarq.ports.clock import Clock, Sleeper

__all__ = ["build_http_client", "read_tokens"]


def read_tokens(environ: Mapping[str, str], variable: str) -> tuple[str, ...]:
    """Lê os tokens separados por vírgula; o valor nunca entra em mensagens de erro."""
    raw = environ.get(variable, "")
    tokens = tuple(item.strip() for item in raw.split(",") if item.strip())
    if not tokens:
        raise ConfigurationError(f"set {variable} with one or more GitHub tokens")
    if len(set(tokens)) != len(tokens):
        raise ConfigurationError(f"{variable} lists the same token more than once")
    return tokens


def build_http_client(  # noqa: PLR0913, PLR0917 - assinatura definida pelo plano
    config: GitHubConfig,
    tokens: Sequence[str],
    archive_root: Path,
    clock: Clock,
    sleeper: Sleeper,
    transport: httpx.BaseTransport | None = None,
    client: httpx.Client | None = None,
    metrics: HttpMetrics | None = None,
    accounts: Mapping[str, str] | None = None,
    activity: ThreadActivity | None = None,
    notify: Callable[[str], None] | None = None,
    pool: TokenPool | None = None,
) -> HttpClient:
    """CachingClient(RawResponseArchive(RateLimitedClient(OutageWaitingClient(RetryingClient(HttpTransport))))).

    Com ``client``, quem chama é o dono do ``httpx.Client`` e o fecha; ``transport`` só vale
    quando o cliente é criado aqui, e nesse caso nada o fecha.

    Com ``metrics``, a cadeia ganha medidores: um no topo (todo pedido), outro logo abaixo do
    cache (pedido que ele não atendeu) e um em cada ``Sleeper`` (esperas do retry e do rate
    limit).

    Com ``accounts`` (token → conta), tokens da mesma conta dividem um orçamento e uma só
    requisição fica em voo por conta.

    Entre o controle de cota e as retentativas fica a espera por queda de rede
    (``github.max_outage_seconds``): sem conexão, a coleta espera e continua sozinha.
    """
    http = (
        client
        if client is not None
        else httpx.Client(timeout=config.timeout_seconds, transport=transport)
    )
    retry_sleeper, limit_sleeper = _sleepers(sleeper, metrics, activity)
    retrying = RetryingClient(HttpTransport(http), retry_sleeper, config.max_retries)
    patient = OutageWaitingClient(retrying, retry_sleeper, config.max_outage_seconds, notify)
    limited = RateLimitedClient(
        patient,
        pool if pool is not None else TokenPool(tokens, accounts),
        clock,
        limit_sleeper,
        config.rate_limit_floor,
        config.max_rate_limit_waits,
    )
    archived = RawResponseArchive(limited, archive_root, clock)
    counted = archived if activity is None else CountingClient(archived, activity.count)
    return _metered_cache(counted, archive_root, metrics, clock)


def _sleepers(
    sleeper: Sleeper, metrics: HttpMetrics | None, activity: ThreadActivity | None = None
) -> tuple[Sleeper, Sleeper]:
    """Os ``Sleeper`` do retry e do rate limit; medidos, se houver ``metrics``.

    Com ``activity``, a espera de rate limit também é somada à thread que esperou.
    """
    if metrics is None:
        return sleeper, sleeper

    def rate_limit_wait(seconds: float) -> None:
        metrics.add_rate_limit_wait(seconds)
        if activity is not None:
            activity.add_wait(seconds)

    return (
        MeteredSleeper(sleeper, metrics.add_retry_wait),
        MeteredSleeper(sleeper, rate_limit_wait),
    )


def _metered_cache(
    archived: HttpClient, archive_root: Path, metrics: HttpMetrics | None, clock: Clock
) -> HttpClient:
    """O cache, com um medidor no topo (pedidos) e outro logo abaixo dele (pedidos à rede)."""
    if metrics is None:
        return CachingClient(archived, archive_root, clock)
    network = MeteredClient(archived, metrics.count_network_request)
    return MeteredClient(CachingClient(network, archive_root, clock), metrics.count_request)
