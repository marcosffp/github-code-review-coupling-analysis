"""Decorator que grava em `brutos/` cada resposta bem-sucedida da API."""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Final

from revarq.adapters.github.http.archive_path import ARCHIVED_HEADERS, archive_path
from revarq.adapters.github.http.http_client import HttpClient
from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse
from revarq.adapters.storage.csv.atomic_file_writer import AtomicFileWriter
from revarq.domain.errors import PermanentError
from revarq.ports.clock import Clock

__all__ = ["RawResponseArchive"]

_SUCCESS_FLOOR: Final = 200
_SUCCESS_CEILING: Final = 300


def _archivable_body(response: HttpResponse) -> Mapping[str, object] | None:
    """Corpo a gravar, ou None se a resposta não é 2xx, não é um objeto JSON ou tem `errors`."""
    if not _SUCCESS_FLOOR <= response.status < _SUCCESS_CEILING:
        return None
    try:
        body = response.json()
    except PermanentError:
        return None
    return None if "errors" in body else body


def _archived_headers(response: HttpResponse) -> dict[str, str]:
    return {name: value for name, value in response.headers.items() if name in ARCHIVED_HEADERS}


class RawResponseArchive:
    """Seguro para várias threads: não tem estado mutável (o ``AtomicFileWriter`` é
    sem estado e usa um temporário único por chamada). Duas threads gravando a mesma
    chave gravam o mesmo conteúdo, e o arquivo final é o de uma delas, inteiro."""

    def __init__(self, inner: HttpClient, root: Path, clock: Clock | None = None) -> None:
        self._inner = inner
        self._root = root
        self._clock = clock
        self._writer = AtomicFileWriter()

    def send(self, request: HttpRequest) -> HttpResponse:
        response = self._inner.send(request)
        body = _archivable_body(response)
        if body is not None:
            self._store(request, response, body)
        return response

    def path_for(self, request: HttpRequest) -> Path:
        return archive_path(self._root, request)

    def _store(
        self, request: HttpRequest, response: HttpResponse, body: Mapping[str, object]
    ) -> None:
        document = {
            "request": {
                "method": request.method,
                "url": request.url,
                "json_body": None if request.json_body is None else dict(request.json_body),
            },
            "status": response.status,
            "headers": _archived_headers(response),
            "body": body,
        }
        if self._clock is not None:
            document["fetched_at"] = self._clock.now().isoformat()
        self._writer.write_text(self.path_for(request), json.dumps(document, ensure_ascii=False))
