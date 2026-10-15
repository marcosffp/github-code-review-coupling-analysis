"""Etapa 1 do protocolo (5.7): percorre a lista embaralhada até a meta de aceitos por linguagem."""

from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Final

from revarq.application.selection.funnel_evaluation import FunnelEvaluation
from revarq.application.selection.walk_progress import WalkProgress
from revarq.application.stage_options import StageOptions
from revarq.application.unit_of_work import RunSummary, UnitOfWorkRunner
from revarq.domain.errors import (
    ConfigurationError,
    ContractViolation,
    ListExhausted,
    PermanentError,
    RepositoryUnavailable,
    TransientError,
)
from revarq.domain.models.candidate_record import DATA_ERROR, UNAVAILABLE, CandidateRecord
from revarq.domain.models.candidate_structure_record import CandidateStructureRecord
from revarq.domain.models.funnel_record import FunnelRecord
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.rejection_record import RejectionRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.rules.round_robin import split_round_robin
from revarq.domain.sampling.seeded_sampler import SeededSampler
from revarq.ports.progress_store import ProgressStore
from revarq.ports.run_logger import RunLogger
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["CandidateLists", "Evaluate", "Preload", "ShuffledWalk", "WalkStores", "walk_order"]

type CandidateLists = Callable[[], Sequence[Mapping[Language, tuple[RepoId, ...]]]]
type Evaluate = Callable[[RepoId, Language], FunnelEvaluation]
type Preload = Callable[[Sequence[RepoId]], None]
type _Units = Mapping[str, tuple[RepoId, int]]

_ORIENTATION: Final = (
    "the candidate list ended before the target: widen the query (lower selection.list_min_stars "
    "or similar) and add a new, later date to selection.list_dates; the walk then continues "
    "in order over the new candidates, without reshuffling what was already evaluated"
)


@dataclass(frozen=True, slots=True)
class WalkStores:
    """Onde o percurso grava: veredito, funil, estrutura, rejeições e os ``repos_<integrante>``."""

    candidates: RecordWriter[CandidateRecord]
    candidate_reader: RecordReader[CandidateRecord]
    funnel: RecordWriter[FunnelRecord]
    structure: RecordWriter[CandidateStructureRecord]
    rejections: RecordWriter[RejectionRecord]
    repositories: Mapping[Member, RecordWriter[RepositoryRecord]]


@dataclass(frozen=True, slots=True)
class _Outcome:
    """O que a avaliação de um candidato devolveu, ainda sem gravar nada."""

    evaluation: FunnelEvaluation | None = None
    error: Exception | None = None

    @property
    def accepted(self) -> bool:
        return self.evaluation is not None and self.evaluation.failure is None

    @property
    def aborts(self) -> bool:
        """Falha que o executor registra e que interrompe o percurso (não é veredito)."""
        return isinstance(self.error, TransientError | PermanentError | ConfigurationError)


@dataclass(frozen=True, slots=True)
class _Walked:
    summary: RunSummary
    accepted: tuple[tuple[int, CandidateRecord], ...]


def walk_order(
    versions: Sequence[Mapping[Language, tuple[RepoId, ...]]],
    language: Language,
    sampler: SeededSampler,
) -> tuple[RepoId, ...]:
    """A ordem do percurso: cada versão da lista é embaralhada e acrescentada em seguida.

    A primeira versão usa ``derive("candidates:<linguagem>")``; a de ordem ``n`` (de 2 em
    diante) usa ``derive("candidates:<linguagem>:v<n>")`` e só traz os candidatos que as
    anteriores não tinham. Assim ampliar a lista nunca reordena o que já foi avaliado. Antes de
    embaralhar, cada versão é ordenada por identificador, de modo que a ordem de entrada não
    importa.
    """
    seen: set[RepoId] = set()
    order: list[RepoId] = []
    for number, version in enumerate(versions, start=1):
        fresh = sorted((repo for repo in version[language] if repo not in seen), key=_by_value)
        label = f"candidates:{language.value}" + ("" if number == 1 else f":v{number}")
        order.extend(sampler.derive(label).sample(fresh, len(fresh)))
        seen.update(fresh)
    return tuple(order)


class ShuffledWalk:
    """Avalia os candidatos em ordem, para na meta e divide os aceitos entre os integrantes.

    A avaliação vai em lotes de ``max(faltam, batch_factor * jobs)`` candidatos, avaliados em
    paralelo, mas a decisão é estritamente na ordem do percurso: grava-se (veredito, funil,
    checkpoint) só até o candidato que completa a meta, ou até a primeira falha; o que foi
    avaliado além disso é descartado, sem gravar nada. Assim o resultado (e os arquivos) não
    depende de ``jobs`` nem de ``batch_factor``. Cada candidato é uma unidade com checkpoint
    (``"<linguagem>:<repo_id>"``): uma reexecução relê o veredito gravado e não reavalia.
    Se a lista de uma linguagem acaba antes da meta, nada é dividido e a etapa levanta
    ``ListExhausted`` com a orientação de ampliar a consulta.
    """

    STAGE: Final = "select-repositories"

    def __init__(  # noqa: PLR0913, PLR0917 - portas e parâmetros do percurso injetados
        self,
        lists: CandidateLists,
        evaluate: Evaluate,
        stores: WalkStores,
        sampler: SeededSampler,
        progress: ProgressStore,
        logger: RunLogger,
        *,
        target: int,
        members: Sequence[Member],
        batch_factor: int = 4,
        preload: Preload | None = None,
    ) -> None:
        if target < 1:
            raise ContractViolation(f"target must be at least 1, got {target}")
        if batch_factor < 1:
            raise ContractViolation(f"batch_factor must be at least 1, got {batch_factor}")
        self._lists = lists
        self._evaluate = evaluate
        self._stores = stores
        self._sampler = sampler
        self._progress = progress
        self._logger = logger
        self._target = target
        self._members = tuple(members)
        self._batch_factor = batch_factor
        self._preload = preload
        self._progress_of = {language: WalkProgress(language, logger) for language in Language}

    def run(self, options: StageOptions) -> RunSummary:
        versions = self._lists()
        orders = {language: walk_order(versions, language, self._sampler) for language in Language}
        if options.only:
            return self._evaluate_only(orders, options)
        summary = RunSummary((), (), ())
        accepted: dict[Language, tuple[tuple[int, CandidateRecord], ...]] = {}
        for language in Language:
            walked = self._walk(language, orders[language], options)
            summary = _merged(summary, walked.summary)
            accepted[language] = walked.accepted
            if walked.summary.has_failures:
                return summary
        self._require_target(accepted, orders)
        self._write_roster(accepted)
        return summary

    def _walk(
        self, language: Language, order: tuple[RepoId, ...], options: StageOptions
    ) -> _Walked:
        accepted: list[tuple[int, CandidateRecord]] = []
        summary = RunSummary((), (), ())
        index = 0
        while len(accepted) < self._target and index < len(order):
            missing = self._target - len(accepted)
            size = max(missing, self._batch_factor * options.jobs)
            batch = order[index : index + size]
            units = {
                _unit_name(language, repo): (repo, index + offset + 1)
                for offset, repo in enumerate(batch)
            }
            outcomes = self._prefetch(language, units, options)
            kept = self._kept_prefix(units, outcomes, missing)
            summary = _merged(summary, self._commit_units(language, kept, outcomes, options))
            if summary.has_failures:
                break
            accepted.extend(self._accepted_among(kept))
            index += len(kept)
        return _Walked(summary, tuple(accepted))

    def _evaluate_only(
        self, orders: Mapping[Language, tuple[RepoId, ...]], options: StageOptions
    ) -> RunSummary:
        summary = RunSummary((), (), ())
        for language, order in orders.items():
            units = {
                _unit_name(language, repo): (repo, position)
                for position, repo in enumerate(order, start=1)
                if options.selects(repo)
            }
            summary = _merged(summary, self._evaluate_units(language, units, options))
        self._logger.info("roster skipped (--only)")
        return summary

    def _evaluate_units(
        self, language: Language, units: _Units, options: StageOptions
    ) -> RunSummary:
        runner = UnitOfWorkRunner(
            self.STAGE,
            self._progress,
            options.skip_policy(self._progress),
            self._logger,
            max_workers=options.jobs,
        )
        # cada candidato é o seu próprio grupo: nenhum recurso local é dividido entre eles
        return runner.run(units, lambda name: self._work(name, language, *units[name]))

    def _prefetch(
        self, language: Language, units: _Units, options: StageOptions
    ) -> dict[str, _Outcome]:
        """Avalia em paralelo, sem gravar, os candidatos do lote que ainda não foram feitos."""
        skip = options.skip_policy(self._progress)
        todo = [name for name in units if not skip.should_skip(self.STAGE, name)]
        if self._preload is not None and todo:
            self._preload([units[name][0] for name in todo])
        with ThreadPoolExecutor(max_workers=options.jobs, thread_name_prefix="revarq-walk") as pool:
            futures = {name: pool.submit(self._attempt, language, units[name][0]) for name in todo}
            return {name: future.result() for name, future in futures.items()}

    def _attempt(self, language: Language, repo: RepoId) -> _Outcome:
        try:
            return _Outcome(evaluation=self._evaluate(repo, language))
        except Exception as error:
            return _Outcome(error=error)

    def _kept_prefix(self, units: _Units, outcomes: Mapping[str, _Outcome], missing: int) -> _Units:
        """Os candidatos do lote, na ordem, até completar a meta ou a primeira falha."""
        verdicts = {record.repo_id: record for record in self._stores.candidate_reader.read_all()}
        kept: dict[str, tuple[RepoId, int]] = {}
        found = 0
        for name, (repo, position) in units.items():
            kept[name] = (repo, position)
            outcome = outcomes.get(name)
            if outcome is None:  # já feito antes: vale o veredito gravado
                record = verdicts.get(repo)
                found += record is not None and record.accepted
            elif outcome.aborts:
                break
            else:
                found += outcome.accepted
            if found >= missing:
                break
        return kept

    def _commit_units(
        self,
        language: Language,
        units: _Units,
        outcomes: Mapping[str, _Outcome],
        options: StageOptions,
    ) -> RunSummary:
        runner = UnitOfWorkRunner(
            self.STAGE, self._progress, options.skip_policy(self._progress), self._logger
        )
        return runner.run(
            units, lambda name: self._commit(name, language, *units[name], outcomes[name])
        )

    def _work(self, unit: str, language: Language, repo: RepoId, position: int) -> None:
        self._commit(unit, language, repo, position, self._attempt(language, repo))

    def _commit(
        self, unit: str, language: Language, repo: RepoId, position: int, outcome: _Outcome
    ) -> None:
        error = outcome.error
        if isinstance(error, RepositoryUnavailable):
            self._save_terminal(repo, language, UNAVAILABLE, position)
            self._progress_of[language].record(UNAVAILABLE)
        elif isinstance(error, ContractViolation):
            self._logger.failure(unit, str(error))
            self._save_terminal(repo, language, DATA_ERROR, position)
            self._progress_of[language].record(DATA_ERROR)
        elif error is not None:
            raise error
        else:
            evaluation = outcome.evaluation
            assert evaluation is not None
            self._save(repo, evaluation, position)
            failure = evaluation.failure
            self._progress_of[language].record(None if failure is None else failure.code)

    def _save(self, repo: RepoId, evaluation: FunnelEvaluation, position: int) -> None:
        failure = evaluation.failure
        rejection = (
            []
            if failure is None
            else [
                RejectionRecord(
                    repo,
                    evaluation.candidate.language,
                    failure.code,
                    failure.value,
                    failure.threshold,
                    position,
                )
            ]
        )
        self._write(repo, evaluation.candidate, evaluation.funnel, rejection, evaluation.structure)

    def _save_terminal(self, repo: RepoId, language: Language, code: str, position: int) -> None:
        candidate = CandidateRecord(repo, language, False, code, None, None, None, None)
        rejection = RejectionRecord(repo, language, code, None, None, position)
        self._write(repo, candidate, FunnelRecord(repo, language), [rejection])

    def _write(
        self,
        repo: RepoId,
        candidate: CandidateRecord,
        funnel: FunnelRecord,
        rejection: list[RejectionRecord],
        structure: CandidateStructureRecord | None = None,
    ) -> None:
        stores = self._stores
        stores.funnel.replace_matching(lambda item: item.repo_id == repo, [funnel])
        stores.structure.replace_matching(
            lambda item: item.repo_id == repo, [] if structure is None else [structure]
        )
        stores.rejections.replace_matching(lambda item: item.repo_id == repo, rejection)
        # o veredito vai por último: é ele que o percurso relê ao retomar
        stores.candidates.replace_matching(lambda item: item.repo_id == repo, [candidate])

    def _accepted_among(self, units: _Units) -> list[tuple[int, CandidateRecord]]:
        verdicts = {record.repo_id: record for record in self._stores.candidate_reader.read_all()}
        found: list[tuple[int, CandidateRecord]] = []
        for repo, position in units.values():
            record = verdicts.get(repo)
            if record is not None and record.accepted:
                found.append((position, record))
        return found

    def _require_target(
        self,
        accepted: Mapping[Language, tuple[tuple[int, CandidateRecord], ...]],
        orders: Mapping[Language, tuple[RepoId, ...]],
    ) -> None:
        short = [
            f"{language.value}: {len(found)} accepted of {self._target} "
            f"({len(orders[language])} candidates walked)"
            for language, found in accepted.items()
            if len(found) < self._target
        ]
        if short:
            raise ListExhausted(f"{'; '.join(short)}. {_ORIENTATION}")

    def _write_roster(
        self, accepted: Mapping[Language, tuple[tuple[int, CandidateRecord], ...]]
    ) -> None:
        shares: dict[Member, list[RepositoryRecord]] = {member: [] for member in self._members}
        for found in accepted.values():
            for member, part in split_round_robin(list(found), self._members).items():
                shares[member].extend(_roster_record(c, member, pos) for pos, c in part)
        for member in self._members:
            self._stores.repositories[member].overwrite(shares[member])
        self._logger.info(
            "roster: "
            + ", ".join(f"{member.value}={len(shares[member])}" for member in self._members)
        )


def _roster_record(candidate: CandidateRecord, member: Member, position: int) -> RepositoryRecord:
    return RepositoryRecord(
        repo_id=candidate.repo_id,
        member=member,
        language=candidate.language,
        status=RepositoryStatus.STARTER,
        stable_release_count=candidate.stable_release_count,
        merged_pr_total=candidate.merged_pr_total,
        reviewed_pr_ratio=candidate.reviewed_pr_ratio,
        bot_pr_ratio=candidate.bot_pr_ratio,
        module_count=None,
        draw_position=position,
    )


def _by_value(repo: RepoId) -> str:
    return repo.value


def _unit_name(language: Language, repo: RepoId) -> str:
    return f"{language.value}:{repo}"


def _merged(first: RunSummary, second: RunSummary) -> RunSummary:
    return RunSummary(
        (*first.completed, *second.completed),
        (*first.skipped, *second.skipped),
        (*first.failed, *second.failed),
    )
