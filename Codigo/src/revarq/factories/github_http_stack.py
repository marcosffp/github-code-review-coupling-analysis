"""Monta a cadeia de clientes HTTP do GitHub (decorators na ordem do design)."""

from collections.abc import Mapping, Sequence
from pathlib import Path

import httpx

from revarq.adapters.github.http.caching_client import CachingClient
from revarq.adapters.github.http.http_client import HttpClient
from revarq.adapters.github.http.http_transport import HttpTransport
from revarq.adapters.github.http.rate_limited_client import RateLimitedClient
from revarq.adapters.github.http.raw_response_archive import RawResponseArchive
from revarq.adapters.github.http.retrying_client import RetryingClient
from revarq.adapters.github.http.token_pool import TokenPool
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
) -> HttpClient:
    """CachingClient(RawResponseArchive(RateLimitedClient(RetryingClient(HttpTransport)))).

    Com ``client``, quem chama é o dono do ``httpx.Client`` e o fecha; ``transport`` só vale
    quando o cliente é criado aqui, e nesse caso nada o fecha.
    """
    http = (
        client
        if client is not None
        else httpx.Client(timeout=config.timeout_seconds, transport=transport)
    )
    retrying = RetryingClient(HttpTransport(http), sleeper, config.max_retries)
    limited = RateLimitedClient(
        retrying,
        TokenPool(tokens),
        clock,
        sleeper,
        config.rate_limit_floor,
        config.max_rate_limit_waits,
    )
    return CachingClient(RawResponseArchive(limited, archive_root), archive_root)
