"""Caminho de um pedido no arquivo bruto, compartilhado por gravação e cache."""

from pathlib import Path

from revarq.adapters.github.http.http_types import HttpRequest
from revarq.adapters.github.http.request_fingerprint import request_fingerprint

__all__ = ["archive_path"]


def archive_path(root: Path, request: HttpRequest) -> Path:
    return root / request.scope / f"{request_fingerprint(request)}.json"
