"""Cliente REST: GET com paginação pelo cabeçalho `Link`."""

import re
from collections.abc import Iterator, Mapping
from typing import Final
from urllib.parse import urlencode, urlsplit

from revarq.adapters.github.http.http_client import HttpClient
from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse
from revarq.domain.errors import (
    ConfigurationError,
    ContractViolation,
    FailFastAbort,
    PermanentError,
    TransientError,
)

__all__ = ["RestClient"]

_HEADERS: Final = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}
_UNAUTHORIZED: Final = 401
_SERVER_ERROR_FLOOR: Final = 500
_CLIENT_ERROR_FLOOR: Final = 400
_SUCCESS_STATUS: Final = 200
_EXPECTED_CLIENT_ERRORS: Final = frozenset({403, 404, 410, 429, 451})
"""Respostas 4xx que têm tratamento próprio (permissão, repositório ausente, limite)."""
_LINK_ENTRY: Final = re.compile(r'<([^>]*)>\s*;\s*rel="([^"]*)"')


def _check_status(response: HttpResponse) -> None:
    status = response.status
    if status == _UNAUTHORIZED:
        raise ConfigurationError("GitHub rejected the token")
    if status >= _SERVER_ERROR_FLOOR:
        raise TransientError(f"GitHub REST server error (HTTP {status})")
    if (
        _CLIENT_ERROR_FLOOR <= status < _SERVER_ERROR_FLOOR
        and status not in _EXPECTED_CLIENT_ERRORS
    ):
        # 400, 422 e afins: a consulta ou o pedido está errado, o que repetir não conserta (3.9)
        raise FailFastAbort(f"GitHub REST: unexpected HTTP {status}; the request is malformed")
    if status != _SUCCESS_STATUS:
        kind = "client error" if status >= _CLIENT_ERROR_FLOOR else "unexpected status"
        raise PermanentError(f"GitHub REST {kind} (HTTP {status})")


def _next_link(response: HttpResponse) -> str | None:
    header = response.header("link")
    if header is None:
        return None
    for entry in _LINK_ENTRY.finditer(header):
        if "next" in entry.group(2).split():
            return str(entry.group(1))
    return None


class RestClient:
    def __init__(self, http: HttpClient, base_url: str) -> None:
        self._http = http
        self._base_url = base_url.rstrip("/")

    def get_json(self, path: str, params: Mapping[str, str], scope: str) -> Mapping[str, object]:
        return self._fetch(self._url(path, params), scope).json()

    def get_pages(
        self, path: str, params: Mapping[str, str], scope: str, max_pages: int
    ) -> Iterator[Mapping[str, object]]:
        if max_pages < 1:
            raise ContractViolation(f"max_pages must be >= 1, got {max_pages}")
        return self._pages(self._url(path, params), scope, max_pages)

    def _pages(self, first_url: str, scope: str, max_pages: int) -> Iterator[Mapping[str, object]]:
        url: str | None = first_url
        for _ in range(max_pages):
            if url is None:
                return
            response = self._fetch(url, scope)
            yield response.json()
            url = self._checked_next(response)

    def _checked_next(self, response: HttpResponse) -> str | None:
        url = _next_link(response)
        if url is not None and urlsplit(url).netloc != urlsplit(self._base_url).netloc:
            raise PermanentError("pagination link points to a different host")
        return url

    def _url(self, path: str, params: Mapping[str, str]) -> str:
        if not path.startswith("/"):
            raise ContractViolation(f"path must start with '/': {path!r}")
        query = urlencode(sorted(params.items()))
        return f"{self._base_url}{path}?{query}" if query else f"{self._base_url}{path}"

    def _fetch(self, url: str, scope: str) -> HttpResponse:
        response = self._http.send(HttpRequest("GET", url, scope, headers=_HEADERS))
        _check_status(response)
        return response
