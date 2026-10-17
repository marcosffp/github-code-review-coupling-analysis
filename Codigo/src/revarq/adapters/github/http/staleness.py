"""Quando uma resposta guardada deixa de valer: a que foi buscada antes do fim do período que cobre.

Uma consulta como ``merged:A..B`` ou ``history(until: B)`` só dá o resultado final depois de ``B``.
Buscada antes disso, a resposta fica **vencida** assim que ``B`` passa; buscada depois, vale para
sempre (tudo o que ela cobre já tinha acontecido). É o que permite começar a coleta antes do corte
do estudo (``window_end``) e completá-la depois, buscando de novo só o que venceu: as janelas que
terminam antes do instante da busca, e os PRs já integrados nelas, não mudam.

O fim do período é o maior instante ISO (``...Z``) do pedido. Pedido sem instante (metadados do
repositório, um PR por identificador) não tem período e nunca vence.
"""

import json
import re
from datetime import datetime
from typing import Final
from urllib.parse import unquote

from revarq.adapters.github.http.http_types import HttpRequest

__all__ = ["request_horizon"]

_ISO: Final = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z")


def request_horizon(request: HttpRequest) -> datetime | None:
    """O maior instante ISO do pedido (URL e corpo), ou ``None`` se ele não tem período."""
    body = "" if request.json_body is None else json.dumps(dict(request.json_body), default=str)
    stamps = _ISO.findall(unquote(request.url) + " " + body)
    return max((datetime.fromisoformat(stamp[:-1] + "+00:00") for stamp in stamps), default=None)
