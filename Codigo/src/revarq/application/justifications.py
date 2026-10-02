"""Leitura de ``logs/justificativas_Pn.txt``: repositórios curtos aceitos com justificativa."""

from revarq.domain.errors import ConfigurationError, ContractViolation
from revarq.domain.models.repo_id import RepoId

__all__ = ["parse_justifications"]

_COMMENT = "#"
_SEPARATOR = ":"


def parse_justifications(text: str) -> frozenset[RepoId]:
    """Repositórios justificados; cada linha é ``<repo_id>: <motivo>``.

    Linhas vazias e as que começam com ``#`` são ignoradas. Uma linha mal formada
    (sem separador, com ``repo_id`` inválido ou com motivo vazio) levanta
    ``ConfigurationError`` com o número da linha.
    """
    repos: set[RepoId] = set()
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if line and not line.startswith(_COMMENT):
            repos.add(_parse_line(line, number))
    return frozenset(repos)


def _parse_line(line: str, number: int) -> RepoId:
    raw_id, found, reason = line.partition(_SEPARATOR)
    if not found or not reason.strip():
        raise ConfigurationError(f"justifications line {number}: expected '<repo_id>: <reason>'")
    try:
        return RepoId.parse(raw_id.strip())
    except ContractViolation as violation:
        raise ConfigurationError(f"justifications line {number}: {violation}") from violation
