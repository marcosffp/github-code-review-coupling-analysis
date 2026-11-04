"""Etapa 1 (funil v1.3): percorre a ordem global por hash até 1.000 aprovados, por prefixo."""

import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Final

from revarq.application.funnel_v13.evaluator import CandidateVerdict
from revarq.application.funnel_v13.fail_fast import FailFastGuard, error_class
from revarq.application.funnel_v13.monitoring import build_report
from revarq.application.funnel_v13.writes import put
from revarq.application.lane_scheduler import LaneScheduler
from revarq.application.stage_options import StageOptions
from revarq.application.unit_of_work import RunSummary, UnitOfWorkRunner
from revarq.domain.errors import ContractViolation
from revarq.domain.funnel.eligibility import REQUIRED_CRITERIA
from revarq.domain.funnel.events import STAGES, FunnelEventRecord, event_result, stage_outcomes
from revarq.domain.funnel.global_order import global_order, prefix_stop
from revarq.domain.funnel.prefix_coverage import require_same_configuration
from revarq.domain.funnel.records import (
    CRITERION_VERSION,
    CriterionEvaluationRecord,
    FunnelDecisionRecord,
)
from revarq.domain.funnel.states import CriterionState, Decision, Rq
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.models.run_stamp import UNKNOWN_STAMP, RunStamp
from revarq.domain.rules.round_robin import split_round_robin
from revarq.ports.progress_store import ProgressStore
from revarq.ports.run_logger import RunLogger
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = [
    "CandidateLists",
    "Evaluate",
    "FunnelWalk",
    "Split",
    "WalkStores",
    "walk_order",
    "walk_plan",
    "without_duplicates",
]

_REPORT_EVERY: Final = 50
_FINAL_ATTEMPT: Final = 2
_REPORT_INTERVAL: Final = timedelta(hours=1)

type CandidateLists = Callable[[], Sequence[Mapping[Language, tuple[RepoId, ...]]]]
type Evaluate = Callable[[RepoId, Language], CandidateVerdict]
type Split = Callable[
    [Sequence[FunnelDecisionRecord], Sequence[Member]], dict[Member, list[FunnelDecisionRecord]]
]

_ELIGIBLE: Final = "ELEGIVEL"
_NOT_ELIGIBLE: Final = "NAO_ELEGIVEL"


class WalkStores:
    """Onde o percurso grava: decisões, avaliações, eventos e os ``repos_<integrante>``."""

    def __init__(  # noqa: PLR0913, PLR0917 - um escritor por arquivo do percurso
        self,
        decisions: RecordWriter[FunnelDecisionRecord],
        decision_reader: RecordReader[FunnelDecisionRecord],
        evaluations: RecordWriter[CriterionEvaluationRecord],
        events: RecordWriter[FunnelEventRecord],
        event_reader: RecordReader[FunnelEventRecord],
        repositories: Mapping[Member, RecordWriter[RepositoryRecord]],
    ) -> None:
        self.decisions = decisions
        self.decision_reader = decision_reader
        self.evaluations = evaluations
        self.events = events
        self.event_reader = event_reader
        self.repositories = repositories


def walk_plan(
    seed: int, versions: Sequence[Mapping[Language, tuple[RepoId, ...]]]
) -> tuple[tuple[RepoId, Language, int], ...]:
    """Ordem global com a rodada (de 1) de cada candidato.

    Cada rodada é ordenada por ``SHA-256(semente ‖ repo_id)`` e as rodadas vêm em sequência;
    as duas linguagens vão juntas, na proporção das listas. Uma rodada nova só traz o que as
    anteriores não tinham, então ampliar a lista nunca reordena o que já foi avaliado.
    """
    seen: set[RepoId] = set()
    plan: list[tuple[RepoId, Language, int]] = []
    for number, version in enumerate(versions, start=1):
        language_of = {repo: language for language, repos in version.items() for repo in repos}
        fresh = {repo: lang for repo, lang in language_of.items() if repo not in seen}
        ranked = global_order(seed, (repo.value for repo in fresh))
        by_value = {repo.value: repo for repo in fresh}
        plan.extend((by_value[v], fresh[by_value[v]], number) for v in ranked)
        seen.update(fresh)
    return tuple(plan)


def walk_order(
    seed: int, versions: Sequence[Mapping[Language, tuple[RepoId, ...]]]
) -> tuple[tuple[RepoId, Language], ...]:
    """A ordem de ``walk_plan`` sem a rodada."""
    return tuple((repo, language) for repo, language, _ in walk_plan(seed, versions))


class FunnelWalk:
    """Avalia em lotes do tamanho do que falta para a meta e fecha o prefixo resolvido.

    Cada candidato é uma unidade com checkpoint (``"<linguagem>:<repo_id>"``). O lote nunca passa
    do que falta, então o conjunto não depende de ``jobs``. A parada é por prefixo (4.5): o
    menor prefixo da ordem com ``target`` elegíveis em que todos estão resolvidos. Antes de
    fechar, cada ``NAO_DETERMINADO`` do prefixo é reavaliado uma vez (passe final); se a falha
    persiste, é gravada como falha persistente e o candidato sai sem ser aprovado. Lista
    esgotada antes da meta não é erro: a etapa registra quantos aprovados obteve.
    """

    STAGE: Final = "select-repositories"

    def __init__(  # noqa: PLR0913 - portas e parâmetros do percurso injetados
        self,
        lists: CandidateLists,
        evaluate: Evaluate,
        stores: WalkStores,
        progress: ProgressStore,
        logger: RunLogger,
        *,
        seed: int,
        target: int,
        members: Sequence[Member],
        now: Callable[[], datetime],
        guard: FailFastGuard | None = None,
        stamp: RunStamp = UNKNOWN_STAMP,
        split: Split = split_round_robin,
        owns: Callable[[RepoId], bool] | None = None,
        lane_scheduler: Callable[[int], LaneScheduler | None] | None = None,
        token_report: Callable[[], str] | None = None,
        batch_floor: int = 1,
    ) -> None:
        if target < 1:
            raise ContractViolation(f"target must be at least 1, got {target}")
        if batch_floor < 1:
            raise ContractViolation(f"batch_floor must be at least 1, got {batch_floor}")
        self._lists = lists
        self._evaluate = evaluate
        self._stores = stores
        self._progress = progress
        self._logger = logger
        self._seed = seed
        self._target = target
        self._batch_floor = batch_floor
        self._members = tuple(members)
        self._split = split
        self._owns = owns
        self._lane_scheduler = lane_scheduler
        self._token_report = token_report
        self._stamp = stamp
        self._guard = guard or FailFastGuard()
        self._now = now
        self._rounds: dict[RepoId, int] = {}
        self._discovered = 0
        self._finished_units = 0
        self._last_report = now()
        self._report_lock = threading.Lock()
        self._jobs = 1

    def run(self, options: StageOptions) -> RunSummary:
        self._jobs = options.jobs
        self._require_same_configuration()
        plan = walk_plan(self._seed, self._lists())
        everyone = tuple((repo, language) for repo, language, _ in plan)
        # a posição é a da ordem global: a mesma em todas as máquinas, tenham ou não a fatia
        positions = {repo: index for index, (repo, _) in enumerate(everyone, start=1)}
        order = tuple(item for item in everyone if self._owns is None or self._owns(item[0]))
        self._rounds = {repo: number for repo, _, number in plan}
        self._discovered = len(order)
        if self._owns is not None:
            self._logger.info(
                f"partition: this member evaluates {len(order)} of {len(everyone)} candidates "
                f"(target {self._target} approved)"
            )
        if options.only:
            self._logger.info("roster skipped (--only)")
            return self._evaluate_units(
                [(repo, lang) for repo, lang in order if options.selects(repo)], positions, options
            )
        summary = RunSummary((), (), ())
        index = 0
        while True:
            decisions = self._decisions()
            ids = [repo.value for repo, _ in order[:index]]
            closed = prefix_stop(ids, _states(decisions), self._target)
            if closed is not None:
                kept = set(closed)
                retry = [(repo, lang) for repo, lang in order[:index] if repo.value in kept]
                if any(decisions[r].retryable for r, _ in retry if r in decisions):
                    self._final_pass(retry, decisions, positions)
                    continue
                self._write_roster([RepoId.parse(value) for value in closed], decisions, positions)
                return summary
            if self._eligible(order[:index], decisions) >= self._target:
                self._final_pass(
                    self._minimal_prefix(order[:index], decisions), decisions, positions
                )
                continue
            if index >= len(order):
                if any(d.retryable for d in decisions.values()):
                    self._final_pass(list(order), decisions, positions)  # última chance
                    decisions = self._decisions()
                self._logger.info(
                    f"list exhausted: {self._eligible(order, decisions)} approved of {self._target}"
                )
                self._write_roster([repo for repo, _ in order], decisions, positions)
                return summary
            # Com a meta de baixo rendimento (RQ4) o que falta encolhe devagar e o lote viraria
            # dezenas de unidades por vez, deixando as pistas ociosas a cada barreira; o piso evita
            # isso. Passar do que falta é inofensivo: o prefixo fecha em ``_minimal_prefix`` e o
            # que está depois dele fica fora do roster e do consolidado.
            size = max(self._target - self._eligible(order[:index], decisions), self._batch_floor)
            batch = order[index : index + size]
            walked = self._evaluate_units(list(batch), positions, options)
            summary = _merged(summary, walked)
            index += len(batch)
            self._write_resolved_roster(order[:index], positions)
            if walked.has_failures:
                return summary

    def _require_same_configuration(self) -> None:
        """Retomar uma pasta gravada com outra configuração científica misturaria critérios."""
        known = self._stamp.config_hash != UNKNOWN_STAMP.config_hash
        require_same_configuration(
            {"saved decisions": self._stores.decision_reader.read_all()},
            (self._stamp.config_hash, CRITERION_VERSION) if known else None,
        )

    def _evaluate_units(
        self,
        batch: Sequence[tuple[RepoId, Language]],
        positions: Mapping[RepoId, int],
        options: StageOptions,
    ) -> RunSummary:
        units = {f"{language.value}:{repo}": (repo, language) for repo, language in batch}
        runner = UnitOfWorkRunner(
            self.STAGE,
            self._progress,
            options.skip_policy(self._progress),
            self._logger,
            max_workers=options.jobs,
            lanes=None if self._lane_scheduler is None else self._lane_scheduler(options.jobs),
        )
        return runner.run(
            units, lambda name: self._work(*units[name], positions[units[name][0]], attempts=1)
        )

    def _work(self, repo: RepoId, language: Language, position: int, *, attempts: int) -> None:
        verdict = self._evaluate(repo, language)
        # o passe final só reavalia o que já falhou: contar essas falhas esperadas no fail-fast
        # seria abortar a etapa por uma rajada que não é um defeito novo
        if attempts == 1:
            self._guard.observe(_technical_class(verdict))
        rq1, failed = verdict.decisions[Rq.RQ1]
        record = FunnelDecisionRecord(
            repo,
            language,
            position,
            rq1,
            verdict.decisions[Rq.RQ2][0],
            verdict.decisions[Rq.RQ3][0],
            verdict.decisions[Rq.RQ4][0],
            failed,
            attempts,
            verdict.database_id,
            **self._stamp.fields(),
        )
        rows = [
            CriterionEvaluationRecord(
                repo, rq, o.code, o.state, o.detail, o.value, o.threshold, **self._stamp.fields()
            )
            for rq, outcomes in verdict.outcomes.items()
            for o in outcomes.values()
            if o.code in REQUIRED_CRITERIA[rq]  # só o que decide a RQ: o resto seria linha órfã
        ]
        put(
            self._stores.evaluations,
            rows,
            lambda item: item.repo_id == repo and item.criterion_version == CRITERION_VERSION,
        )
        # A unidade vai em três gravações, não numa transação (8.2). A decisão vai por último: é ela
        # que o percurso relê ao retomar. Avaliações e eventos têm chave por (repositório,
        # versão/tentativa) e são substituídos, então uma queda no meio refaz a unidade sem deixar
        # decisão sem eventos nem linha repetida.
        self._record_events(repo, language, verdict, attempts)
        put(self._stores.decisions, [record], lambda item: item.repo_id == repo)
        self._report_progress()

    def _record_events(
        self, repo: RepoId, language: Language, verdict: CandidateVerdict, attempt: int
    ) -> None:
        events: list[FunnelEventRecord] = []
        for stage in STAGES:
            cost = verdict.costs.get(stage)
            if cost is None:
                continue
            result, decider = event_result(
                stage_outcomes(stage, verdict.outcomes), persistent=attempt >= _FINAL_ATTEMPT
            )
            events.append(
                FunnelEventRecord(
                    repo_id=repo,
                    language=language,
                    stage=stage,
                    round=self._rounds.get(repo, 1),
                    attempt=attempt,
                    result=result,
                    reason=decider.detail if decider is not None else "no criterion evaluated",
                    value=None if decider is None else decider.value,
                    threshold=None if decider is None else decider.threshold,
                    criterion_version=CRITERION_VERSION,
                    started_at=cost.started_at,
                    finished_at=cost.finished_at,
                    rate_limit_wait_seconds=cost.rate_limit_wait_seconds,
                    graphql_requests=cost.graphql_requests,
                    rest_requests=cost.rest_requests,
                    search_requests=cost.search_requests,
                    cpu_seconds=cost.cpu_seconds,
                    run_id=self._stamp.run_id,
                    execution_id=self._stamp.execution_id,
                    commit_revarq=self._stamp.commit_revarq,
                    tree_clean=self._stamp.tree_clean,
                    config_hash=self._stamp.config_hash,
                )
            )
        put(
            self._stores.events,
            events,
            lambda item: item.repo_id == repo and item.attempt == attempt,
        )

    def _report_progress(self) -> None:
        """O relatório de monitoramento a cada 50 candidatos e, no mínimo, a cada hora."""
        with self._report_lock:
            self._finished_units += 1
            moment = self._now()
            due = (
                self._finished_units % _REPORT_EVERY == 0
                or moment - self._last_report >= _REPORT_INTERVAL
            )
            if not due:
                return
            self._last_report = moment
        report = build_report(
            self._stores.event_reader.read_all(),
            self._stores.decision_reader.read_all(),
            self._discovered,
            self._target,
            moment,
        )
        extra = "" if self._token_report is None else "\n" + self._token_report()
        self._logger.info("monitoring:\n" + report.render() + extra)

    def _final_pass(
        self,
        walked: Sequence[tuple[RepoId, Language]],
        decisions: Mapping[RepoId, FunnelDecisionRecord],
        positions: Mapping[RepoId, int],
    ) -> None:
        """Reavalia uma vez cada retentável. Com pistas, usa o mesmo escalonador do percurso (uma
        thread por conta, sem duplicar nem perder unidade); sem elas, é serial."""
        todo = {
            f"{language.value}:{repo}": (repo, language, decisions[repo])
            for repo, language in walked
            if repo in decisions and decisions[repo].retryable
        }
        scheduler = None
        if self._lane_scheduler is not None and self._jobs > 1 and len(todo) > 1:
            scheduler = self._lane_scheduler(self._jobs)

        def retry(name: str) -> bool:
            repo, language, record = todo[name]
            self._work(repo, language, positions[repo], attempts=record.attempts + 1)
            return True

        if scheduler is None:
            for name in todo:
                retry(name)
            return
        results = scheduler.run(list(todo), retry)
        for name, ok in results.items():
            if not ok:  # a unidade foi abandonada (limite de taxa a cada pedido): conta a tentativa
                repo, _, record = todo[name]
                put(
                    self._stores.decisions,
                    [replace(record, attempts=record.attempts + 1)],
                    _same_repo(repo),
                )

    def _minimal_prefix(
        self,
        walked: Sequence[tuple[RepoId, Language]],
        decisions: Mapping[RepoId, FunnelDecisionRecord],
    ) -> list[tuple[RepoId, Language]]:
        """Do início até o aprovado de número ``target``: só ali o passe final tem efeito."""
        count = 0
        for position, (repo, _) in enumerate(walked, start=1):
            if repo in decisions and decisions[repo].approved:
                count += 1
                if count == self._target:
                    return list(walked[:position])
        return list(walked)

    def _write_resolved_roster(
        self, walked: Sequence[tuple[RepoId, Language]], positions: Mapping[RepoId, int]
    ) -> None:
        """Grava o roster do prefixo já resolvido, para que uma parada antes da meta (prazo,
        falha, Ctrl+C) deixe o que foi aprovado até ali (seção 4.5: "fecha o prefixo resolvido").

        O prefixo resolvido termina no primeiro candidato sem decisão final. O roster definitivo
        sobrescreve este quando a meta é atingida.
        """
        decisions = self._decisions()
        resolved: list[RepoId] = []
        for repo, _ in walked:
            record = decisions.get(repo)
            if record is None or not record.resolved:
                break
            resolved.append(repo)
        self._write_roster(resolved, decisions, positions)

    def _decisions(self) -> dict[RepoId, FunnelDecisionRecord]:
        """As decisões gravadas, com os repetidos por ID numérico já descartados."""
        return without_duplicates(self._stores.decision_reader.read_all())

    def _eligible(
        self,
        walked: Sequence[tuple[RepoId, Language]],
        decisions: Mapping[RepoId, FunnelDecisionRecord],
    ) -> int:
        return sum(1 for repo, _ in walked if repo in decisions and decisions[repo].approved)

    def _write_roster(
        self,
        prefix: Sequence[RepoId],
        decisions: Mapping[RepoId, FunnelDecisionRecord],
        positions: Mapping[RepoId, int],
    ) -> None:
        approved = [
            decisions[repo] for repo in prefix if repo in decisions and decisions[repo].approved
        ]
        shares = self._split(approved, self._members)
        for member in self._members:
            self._stores.repositories[member].overwrite(
                _roster_record(item, member, positions[item.repo_id]) for item in shares[member]
            )
        covered = max((positions[repo] for repo in prefix), default=0)
        self._logger.info(
            f"roster: {len(approved)} approved, resolved up to global position {covered}; "
            + ", ".join(f"{m.value}={len(shares[m])}" for m in self._members)
        )


def _same_repo(repo: RepoId) -> Callable[[FunnelDecisionRecord], bool]:
    return lambda item: item.repo_id == repo


def without_duplicates(
    records: Sequence[FunnelDecisionRecord],
) -> dict[RepoId, FunnelDecisionRecord]:
    """Um repositório renomeado ou transferido aparece com dois nomes e o mesmo ``databaseId``.

    Vale o de menor posição na ordem global, qualquer que seja a ordem em que terminaram de ser
    avaliados; os outros viram ``NAO_ELEGIVEL`` em ``T1`` (duplicado). O que está gravado não muda:
    a regra é aplicada na leitura, então não depende de quem chegou primeiro.
    """
    first: dict[int, FunnelDecisionRecord] = {}
    for record in records:
        key = record.database_id
        if key is not None and (key not in first or record.position < first[key].position):
            first[key] = record
    result: dict[RepoId, FunnelDecisionRecord] = {}
    for record in records:
        key = record.database_id
        duplicate = key is not None and first[key] is not record
        result[record.repo_id] = _as_duplicate(record) if duplicate else record
    return result


def _as_duplicate(record: FunnelDecisionRecord) -> FunnelDecisionRecord:
    return replace(
        record,
        rq1=Decision.NAO_ELEGIVEL,
        rq2=Decision.NAO_ELEGIVEL,
        rq3=Decision.NAO_ELEGIVEL,
        rq4=Decision.NAO_ELEGIVEL,
        failed_criterion="T1",
    )


def _technical_class(verdict: CandidateVerdict) -> str | None:
    """A classe do primeiro critério com falha técnica, ou ``None`` se nenhum falhou."""
    for outcomes in verdict.outcomes.values():
        for outcome in outcomes.values():
            if outcome.state in (CriterionState.FALHA, CriterionState.FALHA_PERSISTENTE):
                return error_class("FALHA", f"{outcome.code} {outcome.detail}")
    return None


def _states(decisions: Mapping[RepoId, FunnelDecisionRecord]) -> dict[str, str | None]:
    """Decisão final por repositório para a regra de prefixo; ``None`` = ainda retentável."""
    states: dict[str, str | None] = {}
    for repo, record in decisions.items():
        if not record.resolved:
            states[repo.value] = None
        else:
            states[repo.value] = _ELIGIBLE if record.approved else _NOT_ELIGIBLE
    return states


def _roster_record(record: FunnelDecisionRecord, member: Member, position: int) -> RepositoryRecord:
    return RepositoryRecord(
        repo_id=record.repo_id,
        member=member,
        language=record.language,
        status=RepositoryStatus.STARTER,
        draw_position=position,
    )


def _merged(first: RunSummary, second: RunSummary) -> RunSummary:
    return RunSummary(
        (*first.completed, *second.completed),
        (*first.skipped, *second.skipped),
        (*first.failed, *second.failed),
    )
