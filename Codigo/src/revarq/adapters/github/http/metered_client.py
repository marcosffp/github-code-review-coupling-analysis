"""Decorator que avisa a cada pedido que passa, antes de delegar."""

from collections.abc import Callable

from revarq.adapters.github.http.http_client import HttpClient
from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse

__all__ = ["MeteredClient"]


class MeteredClient:
    def __init__(self, inner: HttpClient, on_request: Callable[[], None]) -> None:
        self._inner = inner
        self._on_request = on_request

    def send(self, request: HttpRequest) -> HttpResponse:
        self._on_request()
        return self._inner.send(request)
