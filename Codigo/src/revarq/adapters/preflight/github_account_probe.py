"""Conta e limites de cota de cada token, perguntados direto ao GitHub (sem cache nem pool)."""

import hashlib
from collections.abc import Sequence
from typing import Any, Final

import httpx

from revarq.domain.errors import ConfigurationError, TransientError
from revarq.domain.preflight.accounts import TokenIdentity
from revarq.ports.preflight import RateLimits

__all__ = ["GitHubAccountProbe", "token_id"]

_VIEWER: Final = {"query": "query { viewer { login databaseId } }"}
_UNAUTHORIZED: Final = 401


def token_id(token: str) -> str:
    """Identificador estável e não reversível do token, para logs e relatórios."""
    return hashlib.sha256(token.encode()).hexdigest()[:8]


class GitHubAccountProbe:
    """``viewer { login databaseId }`` dá a conta e ``GET /rate_limit`` dá os limites.

    O valor do token nunca entra em mensagens de erro; elas citam só o ``token_id``.
    """

    def __init__(
        self, client: httpx.Client, tokens: Sequence[str], api_url: str, graphql_url: str
    ) -> None:
        self._client = client
        self._tokens = tuple(tokens)
        self._api_url = api_url.rstrip("/")
        self._graphql_url = graphql_url

    def identify(self) -> tuple[TokenIdentity, ...]:
        return tuple(self._identity(token) for token in self._tokens)

    def rate_limits(self) -> tuple[RateLimits, ...]:
        return tuple(self._limits(token) for token in self._tokens)

    def _identity(self, token: str) -> TokenIdentity:
        body = self._json(
            self._client.post(self._graphql_url, json=_VIEWER, headers=_headers(token)), token
        )
        viewer = _dig(body, "data", "viewer")
        if not isinstance(viewer, dict) or viewer.get("databaseId") is None:
            raise ConfigurationError(f"token {token_id(token)}: the API returned no viewer")
        return TokenIdentity(token_id(token), str(viewer["databaseId"]), str(viewer.get("login")))

    def _limits(self, token: str) -> RateLimits:
        response = self._client.get(f"{self._api_url}/rate_limit", headers=_headers(token))
        resources = _dig(self._json(response, token), "resources")
        if not isinstance(resources, dict):
            raise ConfigurationError(f"token {token_id(token)}: /rate_limit has no resources")
        return RateLimits(
            graphql=_limit(resources, "graphql", token),
            search=_limit(resources, "search", token),
            core=_limit(resources, "core", token),
        )

    def _json(self, response: httpx.Response, token: str) -> Any:
        if response.status_code == _UNAUTHORIZED:
            raise ConfigurationError(f"token {token_id(token)} was rejected (401)")
        if response.status_code >= 400:  # noqa: PLR2004 - qualquer erro HTTP
            raise TransientError(f"token {token_id(token)}: HTTP {response.status_code}")
        return response.json()


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}


def _dig(body: Any, *keys: str) -> Any:
    for key in keys:
        if not isinstance(body, dict):
            return None
        body = body.get(key)
    return body


def _limit(resources: dict[str, Any], name: str, token: str) -> int:
    value = _dig(resources, name, "limit")
    if not isinstance(value, int):
        raise ConfigurationError(f"token {token_id(token)}: /rate_limit lacks {name}.limit")
    return value
