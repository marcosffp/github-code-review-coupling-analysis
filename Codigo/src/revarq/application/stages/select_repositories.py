"""Etapa 1: seleção de repositórios. Avalia os candidatos de cada linguagem e sorteia."""

from collections.abc import Callable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from itertools import islice
from typing import Final, Protocol

from revarq.application.stage_options import StageOptions
from revarq.application.unit_of_work import RunSummary, UnitOfWorkRunner
from revarq.domain.criteria.criteria_evaluator import CriteriaEvaluator, CriteriaOutcome
from revarq.domain.criteria.criterion import RepositoryCriterion
from revarq.domain.criteria.repository_evidence import RepositoryEvidence
from revarq.domain.errors import ContractViolation, RepositoryUnavailable
from revarq.domain.models.candidate_record import DATA_ERROR, UNAVAILABLE, CandidateRecord
from revarq.domain.models.language import Language
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.repo_id import RepoId
from revarq.ports.progress_store import ProgressStore
from revarq.ports.repository_search import RepositorySearch
from revarq.ports.run_logger import RunLogger
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["EvaluateCandidates", "SelectRepositories"]

type _Unit = tuple[Language, RepoId]


class _Evaluation(Protocol):
    def search_units(self) -> Mapping[str, _Unit]: ...

    def evaluate(self, units: Mapping[str, _Unit], options: StageOptions) -> RunSummary: ...

    def ready(self) -> bool: ...


class _Draw(Protocol):
    def run(self, options: StageOptions, current: AbstractSet[RepoId]) -> RunSummary: ...


class EvaluateCandidates:
    """Parte com checkpoint da etapa 1: avalia C1 a C10 de cada candidato da busca.

    A unidade de checkpoint é ``"<linguagem>:<repo_id>"``, e a chave do ``CandidateRecord`` é só
    o ``repo_id``: um repositório é candidato de uma única linguagem, a da busca em que apareceu.
    O resultado guarda o primeiro critério reprovado (a avaliação para nele) e só as métricas
    que a avaliação já calculou, para que um reprovado cedo não gaste chamadas à API.

    Dois desfechos são terminais e não bloqueiam o sorteio: repositório indisponível e dado
    do repositório que quebra o contrato. Ambos viram candidato rejeitado e a unidade conclui.
    Falhas transitórias e demais erros permanentes falham a unidade.
    """

    STAGE: Final = "select-repositories"

    def __init__(  # noqa: PLR0913, PLR0917 - portas e parâmetros da busca injetados
        self,
        search: RepositorySearch,
        evidence_factory: Callable[[RepoId, Language], RepositoryEvidence],
        criteria_for: Callable[[Language], Sequence[RepositoryCriterion]],
        writer: RecordWriter[CandidateRecord],
        progress: ProgressStore,
        logger: RunLogger,
        min_stars: int,
        search_limit: int,
        starters: int = 20,
        reserves: int = 4,
        stop_when_ready: bool = False,
        reader: RecordReader[CandidateRecord] | None = None,
    ) -> None:
        self._search = search
        self._evidence_factory = evidence_factory
        self._criteria_for = criteria_for
        self._writer = writer
        self._progress = progress
        self._logger = logger
        self._min_stars = min_stars
        self._search_limit = search_limit
        self._target = starters + reserves
        self._stop_when_ready = stop_when_ready
        self._reader = reader

    def search_units(self) -> Mapping[str, _Unit]:
        """Os candidatos de todas as linguagens, por unidade, sem filtrar por ``only``."""
        units: dict[str, _Unit] = {}
        for language in Language:
            found = self._search.search(language, self._min_stars, self._search_limit)
            units.update({_unit_name(language, repo): (language, repo) for repo in found})
        return units

    def run(self, options: StageOptions) -> RunSummary:
        return self.evaluate(self.search_units(), options)

    def evaluate(self, units: Mapping[str, _Unit], options: StageOptions) -> RunSummary:
        """Avalia as unidades que ``options.only`` seleciona."""
        chosen = {name: unit for name, unit in units.items() if options.selects(unit[1])}
        if self._stop_when_ready and self._reader is not None and not options.only:
            return self._evaluate_in_batches(chosen, options)
        return self._evaluate_all(chosen, options)

    def _evaluate_all(self, chosen: Mapping[str, _Unit], options: StageOptions) -> RunSummary:
        runner = UnitOfWorkRunner(
            self.STAGE,
            self._progress,
            options.skip_policy(self._progress),
            self._logger,
            max_workers=options.jobs,
        )
        # cada candidato é o seu próprio grupo: nenhum recurso local é dividido entre eles
        return runner.run(chosen, lambda name: self._evaluate(name, chosen[name]))

    def _evaluate_in_batches(
        self, chosen: Mapping[str, _Unit], options: StageOptions
    ) -> RunSummary:
        pending = dict(chosen)
        summary = RunSummary((), (), ())
        while pending and not self.ready():
            batch = dict(islice(pending.items(), 25))
            batch_summary = self._evaluate_all(batch, options)
            summary = _merged(summary, batch_summary)
            for unit in batch:
                pending.pop(unit, None)
            if batch_summary.has_failures:
                break
        return summary

    def ready(self) -> bool:
        if self._reader is None:
            return False
        approved = dict.fromkeys(Language, 0)
        for record in self._reader.read_all():
            if record.accepted:
                approved[record.language] += 1
        return all(count >= self._target for count in approved.values())

    def _evaluate(self, unit: str, target: _Unit) -> None:
        language, repo = target
        record = self._candidate_or_terminal(unit, repo, language)
        upsert = getattr(self._writer, "upsert", None)
        if upsert is not None:
            upsert([record])
        else:
            self._writer.replace_matching(lambda existing: existing.repo_id == repo, [record])

    def _candidate_or_terminal(
        self, unit: str, repo: RepoId, language: Language
    ) -> CandidateRecord:
        try:
            return self._candidate(repo, language)
        except RepositoryUnavailable:
            return _rejected(repo, language, UNAVAILABLE)
        except ContractViolation as violation:
            self._logger.failure(unit, str(violation))
            return _rejected(repo, language, DATA_ERROR)

    def _candidate(self, repo: RepoId, language: Language) -> CandidateRecord:
        evidence = self._evidence_factory(repo, language)
        outcome = CriteriaEvaluator(self._criteria_for(language)).evaluate(evidence)
        return _to_record(repo, language, evidence, outcome)


class SelectRepositories:
    """Etapa 1 completa: avalia os candidatos e, se todos foram avaliados, sorteia.

    O sorteio só roda quando toda unidade da busca atual (todas as linguagens) está ``ok`` no
    checkpoint, e não apenas as desta execução: sortear sem um candidato mudaria o resultado.
    Com ``--only`` o conjunto avaliado é parcial, então o sorteio é sempre pulado. O resumo
    devolvido junta o da avaliação e o do sorteio (a unidade ``sorteio``).
    """

    def __init__(
        self, evaluate: _Evaluation, draw: _Draw, progress: ProgressStore, logger: RunLogger
    ) -> None:
        self._evaluate = evaluate
        self._draw = draw
        self._progress = progress
        self._logger = logger

    def run(self, options: StageOptions) -> RunSummary:
        units = self._evaluate.search_units()
        summary = self._evaluate.evaluate(units, options)
        if options.only:
            self._logger.info("draw skipped (--only)")
            return summary
        unfinished = self._unfinished(units)
        if unfinished:
            self._logger.info(f"draw postponed: {unfinished} candidates failed")
            return summary
        drawn = self._draw.run(options, frozenset(repo for _, repo in units.values()))
        return _merged(summary, drawn)

    def _unfinished(self, units: Mapping[str, _Unit]) -> int:
        if self._evaluate.ready():
            return 0
        stage = EvaluateCandidates.STAGE
        statuses = (self._progress.status_of(stage, unit) for unit in units)
        return sum(status is not ProgressStatus.OK for status in statuses)


def _merged(first: RunSummary, second: RunSummary) -> RunSummary:
    return RunSummary(
        (*first.completed, *second.completed),
        (*first.skipped, *second.skipped),
        (*first.failed, *second.failed),
    )


def _unit_name(language: Language, repo: RepoId) -> str:
    return f"{language.value}:{repo}"


def _rejected(repo: RepoId, language: Language, code: str) -> CandidateRecord:
    return CandidateRecord(repo, language, False, code, None, None, None, None)


def _to_record(
    repo: RepoId, language: Language, evidence: RepositoryEvidence, outcome: CriteriaOutcome
) -> CandidateRecord:
    ran = {result.code for result in outcome.results}
    failed = None if outcome.passed else outcome.failed_codes[0]
    return CandidateRecord(
        repo_id=repo,
        language=language,
        accepted=outcome.passed,
        failed_criterion=failed,
        stable_release_count=evidence.stable_release_count() if "C5" in ran else None,
        merged_pr_total=evidence.metadata().merged_pr_total,
        reviewed_pr_ratio=evidence.reviewed_ratio() if "C7" in ran else None,
        bot_pr_ratio=evidence.bot_ratio() if "C8" in ran else None,
    )
