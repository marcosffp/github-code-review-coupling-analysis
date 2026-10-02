"""Promoção de reserva: quem reprova em C11 ou C12 é trocado pela próxima reserva."""

from collections.abc import Sequence
from dataclasses import replace

from revarq.domain.errors import ContractViolation
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus

__all__ = ["promote_next_reserve"]


def promote_next_reserve(
    records: Sequence[RepositoryRecord], failed: RepoId
) -> tuple[RepositoryRecord, ...]:
    """Marca como titular a reserva de menor ``draw_position`` do integrante de ``failed``.

    A ordem das reservas é a do sorteio, não a do arquivo. Sem reserva do mesmo integrante,
    devolve os registros iguais, e quem chama registra a falta. ``ContractViolation`` se
    ``failed`` não consta nos registros ou se alguma reserva do integrante não tem
    ``draw_position``: não há ordem de volta ao arquivo.
    """
    member = _member_of(records, failed)
    position = _next_reserve(records, member)
    if position is None:
        return tuple(records)
    promoted = replace(records[position], status=RepositoryStatus.STARTER)
    return (*records[:position], promoted, *records[position + 1 :])


def _member_of(records: Sequence[RepositoryRecord], failed: RepoId) -> Member:
    for record in records:
        if record.repo_id == failed:
            return record.member
    raise ContractViolation(f"repository not among the records: {failed}")


def _next_reserve(records: Sequence[RepositoryRecord], member: Member) -> int | None:
    """Índice, em ``records``, da reserva de menor posição do sorteio; ``None`` sem reservas."""
    reserves = [
        (_draw_position(record), index)
        for index, record in enumerate(records)
        if record.member is member and record.status is RepositoryStatus.RESERVE
    ]
    return min(reserves)[1] if reserves else None


def _draw_position(record: RepositoryRecord) -> int:
    if record.draw_position is None:
        raise ContractViolation(f"reserve without draw position: {record.repo_id}")
    return record.draw_position
