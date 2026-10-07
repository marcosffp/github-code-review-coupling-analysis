"""Decorator que serve respostas já gravadas em `brutos/` em vez de ir à rede."""

import json
from pathlib import Path

from revarq.adapters.github.http.archive_path import ARCHIVED_HEADERS, archive_path
from revarq.adapters.github.http.http_client import HttpClient
from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse
from revarq.domain.errors import PermanentError

__all__ = ["CachingClient"]


def _corrupted(path: Path, reason: str) -> PermanentError:
    return PermanentError(f"corrupted archive file {path}: {reason}")


def _load_document(path: Path) -> dict[str, object]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise _corrupted(path, "unreadable or not valid JSON") from error
    if not isinstance(document, dict):
        raise _corrupted(path, "not a JSON object")
    return document


def _to_response(path: Path, document: dict[str, object]) -> HttpResponse:
    status = document.get("status")
    body = document.get("body")
    if not isinstance(status, int) or isinstance(status, bool):
        raise _corrupted(path, "missing integer 'status'")
    if not isinstance(body, dict):
        raise _corrupted(path, "missing object 'body'")
    headers = _to_headers(path, document.get("headers"))
    return HttpResponse(status=status, headers=headers, body=json.dumps(body).encode("utf-8"))


def _to_headers(path: Path, stored: object) -> dict[str, str]:
    """Cabeçalhos guardados; arquivos antigos, sem a chave, valem como sem cabeçalhos."""
    if stored is None:
        return {}
    if not isinstance(stored, dict) or not all(
        isinstance(name, str) and isinstance(value, str) for name, value in stored.items()
    ):
        raise _corrupted(path, "'headers' must be an object of strings")
    return {name: value for name, value in stored.items() if name in ARCHIVED_HEADERS}


class CachingClient:
    """Seguro para várias threads: não tem estado mutável; só lê arquivos, que a
    ``RawResponseArchive`` troca de forma atômica (nunca se vê um arquivo pela metade)."""

    def __init__(self, inner: HttpClient, archive_root: Path) -> None:
        self._inner = inner
        self._archive_root = archive_root

    def send(self, request: HttpRequest) -> HttpResponse:
        path = archive_path(self._archive_root, request)
        if path.is_file():
            return _to_response(path, _load_document(path))
        return self._inner.send(request)
