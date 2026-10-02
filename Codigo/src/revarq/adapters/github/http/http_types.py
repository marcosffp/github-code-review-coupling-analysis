"""Valores imutáveis trocados entre os decorators HTTP."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final
from urllib.parse import urlsplit

from revarq.domain.errors import ContractViolation, PermanentError

__all__ = ["HttpRequest", "HttpResponse"]

_METHODS: Final = frozenset({"GET", "POST"})


def _freeze[V](mapping: Mapping[str, V]) -> Mapping[str, V]:
    return MappingProxyType(dict(mapping))


def _deep_plain(value: object) -> object:
    """Copia profunda para tipos JSON simples (dict e list), inclusive de MappingProxyType."""
    if isinstance(value, Mapping):
        return {key: _deep_plain(item) for key, item in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, str | bytes | bytearray):
        return [_deep_plain(item) for item in value]
    return value


def _freeze_body(body: Mapping[str, object]) -> Mapping[str, object]:
    return MappingProxyType({key: _deep_plain(item) for key, item in body.items()})


def _validate_method(method: str) -> None:
    if method not in _METHODS:
        raise ContractViolation(f"unsupported HTTP method: {method!r}")


def _validate_url(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.netloc:
        raise ContractViolation(f"URL must be absolute and https: {url!r}")


def _validate_scope(scope: str) -> None:
    if not scope or scope == "." or "/" in scope or "\\" in scope or ".." in scope:
        raise ContractViolation(f"invalid request scope: {scope!r}")


@dataclass(frozen=True)
class HttpRequest:
    """Pedido HTTP; os cabeçalhos ficam fora do repr porque podem levar o token."""

    method: str
    url: str
    scope: str
    headers: Mapping[str, str] = field(default_factory=dict, repr=False)
    json_body: Mapping[str, object] | None = None

    def __post_init__(self) -> None:
        method = self.method.upper()
        _validate_method(method)
        _validate_url(self.url)
        _validate_scope(self.scope)
        object.__setattr__(self, "method", method)
        object.__setattr__(self, "headers", _freeze(self.headers))
        if self.json_body is not None:
            object.__setattr__(self, "json_body", _freeze_body(self.json_body))

    def with_header(self, name: str, value: str) -> "HttpRequest":
        kept = {key: item for key, item in self.headers.items() if key.lower() != name.lower()}
        return HttpRequest(
            method=self.method,
            url=self.url,
            scope=self.scope,
            headers={**kept, name: value},
            json_body=self.json_body,
        )


@dataclass(frozen=True)
class HttpResponse:
    status: int
    headers: Mapping[str, str]
    body: bytes = field(repr=False)

    def __post_init__(self) -> None:
        normalized = {name.lower(): value for name, value in self.headers.items()}
        object.__setattr__(self, "headers", _freeze(normalized))

    def header(self, name: str) -> str | None:
        return self.headers.get(name.lower())

    def json(self) -> Mapping[str, object]:
        try:
            parsed = json.loads(self.body)
        except ValueError as error:
            raise PermanentError(
                f"response body is not valid JSON (status {self.status})"
            ) from error
        if not isinstance(parsed, dict):
            raise PermanentError(f"response body is not a JSON object (status {self.status})")
        return parsed
