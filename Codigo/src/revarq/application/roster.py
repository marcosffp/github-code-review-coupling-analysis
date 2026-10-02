"""Repositórios que cada etapa processa, lidos de ``repos_Pn.csv``."""

from collections.abc import Callable, Sequence

from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus

__all__ = ["RepositoryRoster"]


class RepositoryRoster:
    """Índice dos registros de repositório, sem repetição de ``repo_id``."""

    def __init__(self, records: Sequence[RepositoryRecord]) -> None:
        self._by_id = _index(records)

    def starters(self) -> tuple[RepositoryRecord, ...]:
        """Os titulares, ordenados por ``repo_id``."""
        return self._sorted(lambda record: record.status is RepositoryStatus.STARTER)

    def checked_starters(self) -> tuple[RepositoryRecord, ...]:
        """Os titulares já checados pela etapa 3 (``module_count`` preenchido), por ``repo_id``."""
        return self._sorted(
            lambda record: (
                record.status is RepositoryStatus.STARTER and record.module_count is not None
            )
        )

    def accepted(self) -> tuple[RepositoryRecord, ...]:
        """Titulares e reservas, ordenados por ``repo_id``."""
        return self._sorted(lambda record: record.is_accepted)

    def language_of(self, repo: RepoId) -> Language:
        return self.get(repo).language

    def get(self, repo: RepoId) -> RepositoryRecord:
        """Registro do repositório; ``ContractViolation`` se ele não consta."""
        record = self._by_id.get(repo)
        if record is None:
            raise ContractViolation(f"repository not in the roster: {repo}")
        return record

    def _sorted(self, keep: Callable[[RepositoryRecord], bool]) -> tuple[RepositoryRecord, ...]:
        chosen = [record for record in self._by_id.values() if keep(record)]
        return tuple(sorted(chosen, key=lambda record: record.repo_id.value))


def _index(records: Sequence[RepositoryRecord]) -> dict[RepoId, RepositoryRecord]:
    by_id: dict[RepoId, RepositoryRecord] = {}
    for record in records:
        if record.repo_id in by_id:
            raise ContractViolation(f"duplicate repository in the roster: {record.repo_id}")
        by_id[record.repo_id] = record
    return by_id
