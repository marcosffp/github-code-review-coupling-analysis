"""Divisão dos aceitos entre os integrantes, um a um, em rodízio (protocolo 5.7)."""

from collections.abc import Sequence

from revarq.domain.errors import ContractViolation
from revarq.domain.models.member import Member

__all__ = ["split_round_robin"]


def split_round_robin[T](items: Sequence[T], members: Sequence[Member]) -> dict[Member, list[T]]:
    """O item ``i`` (de 0) vai para ``members[i % len(members)]``.

    Todo integrante aparece no resultado, com lista vazia se não recebeu nenhum item. Quem chama
    separa por linguagem antes: cada linguagem recomeça pelo primeiro integrante.
    """
    if not members:
        raise ContractViolation("at least one member is required to split the repositories")
    if len(set(members)) != len(members):
        raise ContractViolation("members must not repeat")
    shares: dict[Member, list[T]] = {member: [] for member in members}
    for index, item in enumerate(items):
        shares[members[index % len(members)]].append(item)
    return shares
