"""Sorteio dos titulares e reservas (1.3) e divisão entre os integrantes (tabela 2.1)."""

from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from itertools import groupby
from types import MappingProxyType
from typing import Final

from revarq.application.stage_options import StageOptions
from revarq.application.unit_of_work import RunSummary, UnitOfWorkRunner
from revarq.domain.errors import ContractViolation
from revarq.domain.models.candidate_record import CandidateRecord
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.sampling.seeded_sampler import SeededSampler
from revarq.ports.progress_store import ProgressStore
from revarq.ports.run_logger import RunLogger
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["DrawRepositories", "draw_repositories"]

_MEMBER_PAIRS: Mapping[Language, tuple[Member, Member]] = MappingProxyType(
    {
        Language.JAVA: (Member.P1, Member.P2),
        Language.TYPESCRIPT: (Member.P3, Member.P4),
        Language.PYTHON: (Member.P5, Member.P6),
    }
)


def draw_repositories(
    candidates: Sequence[CandidateRecord],
    sampler: SeededSampler,
    starters: int,
    reserves: int,
) -> tuple[RepositoryRecord, ...]:
    """Sorteia ``starters + reserves`` aprovados por linguagem e os distribui.

    Os aprovados são ordenados por ``repo_id`` antes do sorteio, que usa
    ``sampler.derive(f"repos:{linguagem}")``; o resultado não depende da ordem de entrada. As
    primeiras ``starters`` posições são titulares e as ``reserves`` últimas são reservas. A
    posição ímpar (contando de 1) vai para o primeiro integrante da linguagem e a par, para o
    segundo. Cada registro leva em ``draw_position`` a posição (de 1 a ``starters + reserves``) no
    sorteio da sua linguagem. Faltando aprovados numa linguagem, levanta ``ContractViolation``
    com a contagem.
    """
    drawn: list[RepositoryRecord] = []
    for language in Language:
        drawn.extend(_draw_language(candidates, language, sampler, starters, reserves))
    return tuple(drawn)


def _draw_language(
    candidates: Sequence[CandidateRecord],
    language: Language,
    sampler: SeededSampler,
    starters: int,
    reserves: int,
) -> list[RepositoryRecord]:
    approved = _approved(candidates, language)
    needed = starters + reserves
    if len(approved) < needed:
        raise ContractViolation(
            f"{language.value}: {len(approved)} approved candidates, {needed} needed for the draw"
        )
    chosen = sampler.derive(f"repos:{language.value}").sample(approved, needed)
    return [_to_record(candidate, index, starters) for index, candidate in enumerate(chosen)]


def _approved(candidates: Sequence[CandidateRecord], language: Language) -> list[CandidateRecord]:
    approved = [item for item in candidates if item.accepted and item.language is language]
    return sorted(approved, key=lambda item: item.repo_id.value)


def _to_record(candidate: CandidateRecord, index: int, starters: int) -> RepositoryRecord:
    first, second = _MEMBER_PAIRS[candidate.language]
    is_starter = index < starters
    return RepositoryRecord(
        repo_id=candidate.repo_id,
        member=first if index % 2 == 0 else second,
        language=candidate.language,
        status=RepositoryStatus.STARTER if is_starter else RepositoryStatus.RESERVE,
        stable_release_count=candidate.stable_release_count,
        merged_pr_total=candidate.merged_pr_total,
        reviewed_pr_ratio=candidate.reviewed_pr_ratio,
        bot_pr_ratio=candidate.bot_pr_ratio,
        module_count=None,
        draw_position=index + 1,
    )


class DrawRepositories:
    """Lê os candidatos, sorteia, grava os seis ``repos_Pn`` e registra a ordem sorteada.

    O sorteio é uma unidade com checkpoint (``STAGE``/``UNIT``): concluído, só se repete com
    ``--force``. Só entram candidatos da busca atual; registros de buscas antigas são ignorados.
    """

    STAGE: Final = "draw-repositories"
    UNIT: Final = "sorteio"

    def __init__(  # noqa: PLR0913, PLR0917 - portas e parâmetros do sorteio injetados
        self,
        reader: RecordReader[CandidateRecord],
        writers: Mapping[Member, RecordWriter[RepositoryRecord]],
        sampler: SeededSampler,
        progress: ProgressStore,
        logger: RunLogger,
        starters: int,
        reserves: int,
    ) -> None:
        self._reader = reader
        self._writers = writers
        self._sampler = sampler
        self._progress = progress
        self._logger = logger
        self._starters = starters
        self._reserves = reserves

    def run(self, options: StageOptions, current: AbstractSet[RepoId]) -> RunSummary:
        """Sorteia entre os candidatos de ``current`` (os repositórios da busca atual)."""
        runner = UnitOfWorkRunner(
            self.STAGE, self._progress, options.skip_policy(self._progress), self._logger
        )
        return runner.run([self.UNIT], lambda _unit: self._draw(current))

    def _draw(self, current: AbstractSet[RepoId]) -> None:
        """Sorteia e só então grava, de modo que uma falha não deixa arquivos pela metade."""
        candidates = [item for item in self._reader.read_all() if item.repo_id in current]
        drawn = draw_repositories(candidates, self._sampler, self._starters, self._reserves)
        for member in Member:
            self._writers[member].overwrite([record for record in drawn if record.member is member])
        self._log_order(drawn)

    def _log_order(self, drawn: Sequence[RepositoryRecord]) -> None:
        for language, records in groupby(drawn, key=lambda record: record.language):
            order = ", ".join(
                f"{position} {record.repo_id}" for position, record in enumerate(records, start=1)
            )
            self._logger.info(f"draw {language.value}: {order}")
