"""Etapa 9: junta os arquivos ``_Pn`` dos integrantes nos consolidados."""

from collections import defaultdict
from collections.abc import Callable, Sequence
from typing import Any

from revarq.domain.errors import ContractViolation
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.ports.consolidation_file import ConsolidationFile
from revarq.ports.storage import RecordWriter

__all__ = ["Consolidate"]

_KEY_SEPARATOR = ","


class Consolidate:
    """Grava ``<schema>_consolidado.csv`` e ``repos_final.csv`` (só os titulares).

    O consolidado de ``repos`` guarda todas as linhas. Os demais arquivos guardam só
    os repositórios titulares, o mesmo conjunto de ``repos_final``. Uma chave repetida
    entre integrantes (mesmo em repositório descartado) é ``ContractViolation`` e
    aborta a etapa antes de qualquer gravação, para o arquivo voltar ao dono.

    As gravações em arquivos diferentes não são atômicas entre si: uma falha no meio
    deixa parte dos consolidados novos, e basta rodar a etapa de novo.
    """

    def __init__(
        self,
        files: Sequence[ConsolidationFile[Any]],
        repositories: ConsolidationFile[RepositoryRecord],
        final_repositories: RecordWriter[RepositoryRecord],
        members: Sequence[Member] = tuple(Member),
        guard: Callable[[], None] | None = None,
    ) -> None:
        if any(file.name == repositories.name for file in files):
            raise ContractViolation(
                f"{repositories.name} is the repositories file and cannot be a plain file"
            )
        self._files = tuple(files)
        self._repositories = repositories
        self._final_repositories = final_repositories
        self._members = tuple(members)
        self._guard = guard

    def run(self) -> None:
        """Junta todos os schemas; só grava se nenhum deles tiver chave repetida.

        Com ``guard`` (a conferência do prefixo global), ele roda antes de qualquer leitura de
        arquivo e, se recusar o conjunto, nada é gravado.
        """
        if self._guard is not None:
            self._guard()
        repository_records = _merge(self._repositories, self._members)
        starters = _starters(repository_records)
        final_set = {record.repo_id for record in starters}
        merged = [
            (file, _only(file, _merge(file, self._members), final_set)) for file in self._files
        ]
        self._repositories.target.overwrite(repository_records)
        for file, records in merged:
            file.target.overwrite(records)
        self._final_repositories.overwrite(starters)


def _merge[R](file: ConsolidationFile[R], members: Sequence[Member]) -> list[R]:
    records: list[R] = []
    owners: defaultdict[tuple[str, ...], list[Member]] = defaultdict(list)
    for member in members:
        for record in file.read_member(member).read_all():
            owners[file.key_of(record)].append(member)
            records.append(record)
    _require_no_repeated_key(file.name, owners)
    return records


def _require_no_repeated_key(name: str, owners: dict[tuple[str, ...], list[Member]]) -> None:
    repeated = sorted(key for key, members in owners.items() if len(members) > 1)
    if repeated:
        key = repeated[0]
        members = ", ".join(member.value for member in owners[key])
        raise ContractViolation(
            f"{name}: key {_KEY_SEPARATOR.join(key)} appears in members {members}"
        )


def _only[R](file: ConsolidationFile[R], records: list[R], repos: set[RepoId]) -> list[R]:
    return [record for record in records if file.repo_of(record) in repos]


def _starters(records: list[RepositoryRecord]) -> list[RepositoryRecord]:
    return [record for record in records if record.status is RepositoryStatus.STARTER]
