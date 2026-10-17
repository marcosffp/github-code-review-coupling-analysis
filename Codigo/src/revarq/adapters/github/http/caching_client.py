"""Decorator que serve respostas já gravadas em `brutos/` em vez de ir à rede."""

import json
from datetime import UTC, datetime
from pathlib import Path

from revarq.adapters.github.http.archive_path import ARCHIVED_HEADERS, archive_path
from revarq.adapters.github.http.http_client import HttpClient
from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse
from revarq.adapters.github.http.staleness import request_horizon
from revarq.domain.errors import PermanentError
from revarq.domain.rules.staleness import is_stale
from revarq.ports.clock import Clock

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


def _fetched_at(path: Path, document: dict[str, object]) -> datetime:
    """Quando a resposta foi buscada: o campo gravado, ou a data do arquivo nos antigos."""
    stored = document.get("fetched_at")
    if isinstance(stored, str):
        try:
            return datetime.fromisoformat(stored)
        except ValueError:
            pass
    return datetime.fromtimestamp(path.stat().st_mtime, UTC)


class CachingClient:
    """Seguro para várias threads: não tem estado mutável; só lê arquivos, que a
    ``RawResponseArchive`` troca de forma atômica (nunca se vê um arquivo pela metade)."""

    def __init__(self, inner: HttpClient, archive_root: Path, clock: Clock | None = None) -> None:
        self._inner = inner
        self._archive_root = archive_root
        self._clock = clock

    def send(self, request: HttpRequest) -> HttpResponse:
        path = archive_path(self._archive_root, request)
        if path.is_file():
            document = _load_document(path)
            if not self._is_stale(request, path, document):
                return _to_response(path, document)
        return self._inner.send(request)

    def _is_stale(self, request: HttpRequest, path: Path, document: dict[str, object]) -> bool:
        """Vencida: buscada antes do fim do período do pedido e esse fim já passou (veja
        ``staleness``). Sem relógio o cache vale sempre, como antes."""
        if self._clock is None:
            return False
        horizon = request_horizon(request)
        if horizon is None:
            return False
        return is_stale(horizon, _fetched_at(path, document), self._clock.now())
