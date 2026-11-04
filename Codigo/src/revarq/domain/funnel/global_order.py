"""Ordem global por hash e parada por prefixo (seção 4.5)."""

import hashlib
from collections.abc import Iterable, Mapping, Sequence

from revarq.domain.errors import ContractViolation

__all__ = ["global_order", "prefix_stop"]

_FINAL = frozenset({"ELEGIVEL", "NAO_ELEGIVEL"})


def global_order(seed: int, repo_ids: Iterable[str]) -> tuple[str, ...]:
    """Ordena por ``SHA-256(seed ‖ repo_id)``; ampliar a lista não reordena o já visto."""
    unique = set(repo_ids)
    return tuple(sorted(unique, key=lambda repo: (_digest(seed, repo), repo)))


def prefix_stop(
    order: Sequence[str], decisions: Mapping[str, str | None], target: int
) -> tuple[str, ...] | None:
    """Menor prefixo da ordem com ``target`` ``ELEGIVEL`` e todos os membros em estado final.

    ``decisions`` mapeia repo → decisão final (``None`` se ainda pendente). Devolve ``None``
    enquanto o prefixo não está resolvido; o término fora de ordem não adianta a inclusão.
    """
    if target < 1:
        raise ContractViolation("target must be positive")
    eligible = 0
    for index, repo in enumerate(order):
        if decisions.get(repo) == "ELEGIVEL":
            eligible += 1
        if eligible >= target:
            prefix = tuple(order[: index + 1])
            if all(decisions.get(r) in _FINAL for r in prefix):
                return prefix
            return None
    return None


def _digest(seed: int, repo_id: str) -> str:
    return hashlib.sha256(f"{seed}|{repo_id}".encode()).hexdigest()
