"""Chave estável de um pedido para o arquivo bruto e o cache."""

import hashlib
import json

from revarq.adapters.github.http.http_types import HttpRequest

__all__ = ["request_fingerprint"]


def _canonical_body(request: HttpRequest) -> str:
    body = None if request.json_body is None else dict(request.json_body)
    return json.dumps(body, sort_keys=True, separators=(",", ":"))


def request_fingerprint(request: HttpRequest) -> str:
    """SHA-256 de método, URL e corpo canônico; os cabeçalhos (e o token) ficam de fora."""
    canonical = "\n".join((request.method, request.url, _canonical_body(request)))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
