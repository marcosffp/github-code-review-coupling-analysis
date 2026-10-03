"""Caminho de um pedido no arquivo bruto, compartilhado por gravação e cache."""

from pathlib import Path
from typing import Final

from revarq.adapters.github.http.http_types import HttpRequest
from revarq.adapters.github.http.request_fingerprint import request_fingerprint

__all__ = ["ARCHIVED_HEADERS", "archive_path"]

# Únicos cabeçalhos que vão para `brutos/`. O `link` é necessário para paginar pelo cache.
# Os de limite de uso ficam de fora de propósito: uma resposta vinda do cache não gasta
# orçamento e não pode atualizar o contador. Autenticação e cookies nunca são gravados.
ARCHIVED_HEADERS: Final = frozenset({"link"})


def archive_path(root: Path, request: HttpRequest) -> Path:
    return root / request.scope / f"{request_fingerprint(request)}.json"
