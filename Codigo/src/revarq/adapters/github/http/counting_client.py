"""Decorator que conta, por recurso, cada pedido que chega à rede."""

from collections.abc import Callable

from revarq.adapters.github.http.http_client import HttpClient
from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse
from revarq.adapters.github.http.rate_limited_client import resource_for

__all__ = ["CountingClient"]


class CountingClient:
    def __init__(self, inner: HttpClient, on_request: Callable[[str], None]) -> None:
        self._inner = inner
        self._on_request = on_request

    def send(self, request: HttpRequest) -> HttpResponse:
        self._on_request(resource_for(request))
        return self._inner.send(request)
