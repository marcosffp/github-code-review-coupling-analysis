"""Contrato dos clientes HTTP e dos decorators que os envolvem."""

from typing import Protocol

from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse

__all__ = ["HttpClient"]


class HttpClient(Protocol):
    def send(self, request: HttpRequest) -> HttpResponse: ...
