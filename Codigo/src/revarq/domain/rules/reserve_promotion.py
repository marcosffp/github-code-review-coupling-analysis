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
    """Marca como titular a primeira reserva, na ordem dos registros, do integrante de ``failed``.

    Sem reserva do mesmo integrante, devolve os registros iguais, e quem chama registra a
    falta. ``ContractViolation`` se ``failed`` não consta nos registros.
    """
    member = _member_of(records, failed)
    position = _first_reserve(records, member)
    if position is None:
        return tuple(records)
    promoted = replace(records[position], status=RepositoryStatus.STARTER)
    return (*records[:position], promoted, *records[position + 1 :])


def _member_of(records: Sequence[RepositoryRecord], failed: RepoId) -> Member:
    for record in records:
        if record.repo_id == failed:
            return record.member
    raise ContractViolation(f"repository not among the records: {failed}")


def _first_reserve(records: Sequence[RepositoryRecord], member: Member) -> int | None:
    for position, record in enumerate(records):
        if record.member is member and record.status is RepositoryStatus.RESERVE:
            return position
    return None
