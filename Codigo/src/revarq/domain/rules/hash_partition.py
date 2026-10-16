"""Partição dos aceitos por hash do repositório (documento v1.3, seção 8.1)."""

import hashlib
from collections.abc import Callable, Sequence

from revarq.domain.errors import ContractViolation
from revarq.domain.models.member import Member

__all__ = ["hash_slot", "split_by_hash"]


def hash_slot(salt: str, repo_key: str, slots: int) -> int:
    """``SHA-256(sal ‖ repo_id)`` módulo ``slots``: a fatia do repositório, estável e sem estado."""
    if slots < 1:
        raise ContractViolation("slots must be at least 1")
    digest = hashlib.sha256(f"{salt}|{repo_key}".encode()).digest()
    return int.from_bytes(digest[:8], "big") % slots


def split_by_hash[T](
    items: Sequence[T],
    members: Sequence[Member],
    salt: str,
    key: Callable[[T], str],
) -> dict[Member, list[T]]:
    """O item vai para ``members[hash_slot(salt, key(item), len(members))]``.

    A fatia de um repositório não depende dos demais: ampliar a lista nunca muda quem já foi
    atribuído, e a união das fatias é a lista, com interseção vazia. O sal da partição é outro
    que o da ordem de avaliação. Todo integrante aparece, com lista vazia se não recebeu nada.
    """
    if not members:
        raise ContractViolation("at least one member is required to split the repositories")
    if len(set(members)) != len(members):
        raise ContractViolation("members must not repeat")
    if not salt:
        raise ContractViolation("the partition salt must not be empty")
    shares: dict[Member, list[T]] = {member: [] for member in members}
    for item in items:
        shares[members[hash_slot(salt, key(item), len(members))]].append(item)
    return shares
