"""Etapa 9: junta os arquivos ``_Pn`` dos integrantes nos consolidados."""

from collections import defaultdict
from collections.abc import Callable, Sequence
from typing import Any

from revarq.domain.errors import ContractViolation
from revarq.domain.funnel.prefix_coverage import PrefixCoverage
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.ports.consolidation_file import ConsolidationFile
from revarq.ports.storage import RecordWriter

__all__ = ["Consolidate"]

_KEY_SEPARATOR = ","
_SHOWN = 5


class Consolidate:
    """Grava ``<schema>_consolidado.csv`` e ``repos_final.csv`` (só os titulares).

    O consolidado de ``repos`` guarda todas as linhas do prefixo global (todas, no piloto). Os
    demais arquivos guardam só os repositórios titulares, o mesmo conjunto de ``repos_final``.
    Uma chave repetida entre integrantes (mesmo em repositório descartado) é ``ContractViolation`` e
    aborta a etapa antes de qualquer gravação, para o arquivo voltar ao dono.

    As gravações em arquivos diferentes não são atômicas entre si: uma falha no meio
    deixa parte dos consolidados novos, e basta rodar a etapa de novo.
    """

    def __init__(  # noqa: PLR0913, PLR0917 - as conferências são parâmetros opcionais
        self,
        files: Sequence[ConsolidationFile[Any]],
        repositories: ConsolidationFile[RepositoryRecord],
        final_repositories: RecordWriter[RepositoryRecord],
        members: Sequence[Member] = tuple(Member),
        guard: Callable[[], PrefixCoverage | None] | None = None,
        freshness: Callable[[int | None], None] | None = None,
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
        self._freshness = freshness

    def run(self) -> None:
        """Junta todos os schemas; só grava se nenhum deles tiver chave repetida.

        Com ``guard`` (a conferência do prefixo global), ele roda antes de qualquer leitura de
        arquivo e, se recusar o conjunto, nada é gravado.
        """
        coverage = None if self._guard is None else self._guard()
        prefix = None if coverage is None else coverage.prefix
        if self._freshness is not None:
            self._freshness(prefix)
        repository_records = _within_prefix(_merge(self._repositories, self._members), prefix)
        starters = _starters(repository_records)
        if coverage is not None:
            _require_roster(coverage, starters)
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


def _require_roster(coverage: PrefixCoverage, starters: list[RepositoryRecord]) -> None:
    """Todo aprovado do prefixo tem de estar no roster do seu integrante.

    As decisões cobrem o prefixo (``check-prefix``), mas o conjunto final sai do roster, que só o
    percurso completo grava (``--only`` grava a decisão e não o roster). Sem esta conferência um
    aprovado ficaria de fora do estudo em silêncio.
    """
    listed = {record.repo_id for record in starters}
    missing = [repo.value for repo in coverage.approved_in_prefix if repo not in listed]
    if missing:
        shown = ", ".join(missing[:_SHOWN]) + (", ..." if len(missing) > _SHOWN else "")
        raise ContractViolation(
            f"{len(missing)} approved repositories of the global prefix have no roster row "
            f"({shown}): the roster is written only when a member's walk ends, and only up to its "
            "own target (--only does not write it). Raise [selection] partition_margin in that "
            "member's revarq.toml (it is not part of the frozen hash) and run scripts/coletar.sh "
            "again"
        )


def _within_prefix(records: list[RepositoryRecord], prefix: int | None) -> list[RepositoryRecord]:
    """Só o prefixo global (documento v1.3, 4.5): quem está depois do aprovado de número
    ``target`` fica de fora, mesmo que sua máquina o tenha aprovado. Sem prefixo (piloto) nada sai.

    Cada máquina aprova até a meta própria (com margem), então a união passa da meta; sem este
    corte o estudo teria mais repositórios que o declarado, e os que terminaram por último
    sairiam por ordem de término, o que o documento proíbe."""
    if prefix is None:
        return records
    return [r for r in records if r.draw_position is None or r.draw_position <= prefix]


def _starters(records: list[RepositoryRecord]) -> list[RepositoryRecord]:
    return [record for record in records if record.status is RepositoryStatus.STARTER]
