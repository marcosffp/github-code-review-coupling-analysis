"""Classificação das falhas de rede do git que valem uma nova tentativa."""

import re
from typing import Final

__all__ = ["is_transient_git_error"]

# Sinais de que o servidor ou o caminho até ele falhou por um instante.
_TRANSIENT_MARKERS: Final = (
    "kex_exchange_identification",
    "ssh_exchange_identification",
    "connection reset",
    "connection closed by",
    "connection timed out",
    "could not read from remote repository",
    "early eof",
    "rpc failed",
    "the remote end hung up unexpectedly",
)

# Falhas que repetir não resolve; vencem qualquer sinal transitório da mesma saída
# (por exemplo, "Permission denied" também termina com "Could not read from remote").
_PERMANENT_MARKERS: Final = (
    "permission denied",
    "authentication failed",
    "repository not found",
    "not found",
    "not our ref",
    "invalid object",
    "invalid sha",
    "could not read username",
)

# "The requested URL returned error: 503", 429 ou qualquer 5xx.
_HTTP_TRANSIENT: Final = re.compile(r"returned error: (?:429|5\d\d)\b")


def is_transient_git_error(message: str) -> bool:
    """Diz se a mensagem de erro do git descreve uma falha de rede passageira."""
    text = message.lower()
    if any(marker in text for marker in _PERMANENT_MARKERS):
        return False
    return any(marker in text for marker in _TRANSIENT_MARKERS) or bool(
        _HTTP_TRANSIENT.search(text)
    )
