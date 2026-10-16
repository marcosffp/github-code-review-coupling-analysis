"""Etapa 1 (funil v1.3): percorre a ordem global por hash até 1.000 aprovados, por prefixo."""

from collections.abc import Callable, Mapping, Sequence
from typing import Final

from revarq.application.funnel_v13.evaluator import CandidateVerdict
from revarq.application.stage_options import StageOptions
from revarq.application.unit_of_work import RunSummary, UnitOfWorkRunner
from revarq.domain.errors import ContractViolation
from revarq.domain.funnel.global_order import global_order, prefix_stop
from revarq.domain.funnel.records import (
    CRITERION_VERSION,
    CriterionEvaluationRecord,
    FunnelDecisionRecord,
)
from revarq.domain.funnel.states import Rq
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.rules.round_robin import split_round_robin
from revarq.ports.progress_store import ProgressStore
from revarq.ports.run_logger import RunLogger
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["CandidateLists", "Evaluate", "FunnelWalk", "WalkStores", "walk_order"]

type CandidateLists = Callable[[], Sequence[Mapping[Language, tuple[RepoId, ...]]]]
type Evaluate = Callable[[RepoId, Language], CandidateVerdict]

_ELIGIBLE: Final = "ELEGIVEL"
_NOT_ELIGIBLE: Final = "NAO_ELEGIVEL"


class WalkStores:
    """Onde o percurso grava: decisões, avaliações por critério e os ``repos_<integrante>``."""

    def __init__(
        self,
        decisions: RecordWriter[FunnelDecisionRecord],
        decision_reader: RecordReader[FunnelDecisionRecord],
        evaluations: RecordWriter[CriterionEvaluationRecord],
        repositories: Mapping[Member, RecordWriter[RepositoryRecord]],
    ) -> None:
        self.decisions = decisions
        self.decision_reader = decision_reader
        self.evaluations = evaluations
        self.repositories = repositories


def walk_order(
    seed: int, versions: Sequence[Mapping[Language, tuple[RepoId, ...]]]
) -> tuple[tuple[RepoId, Language], ...]:
    """Ordem global: cada rodada por ``SHA-256(semente ‖ repo_id)``, as rodadas em sequência.

    As duas linguagens vão juntas, na proporção das listas. Uma rodada nova só traz o que as
    anteriores não tinham, então ampliar a lista nunca reordena o que já foi avaliado.
    """
    seen: set[RepoId] = set()
    order: list[tuple[RepoId, Language]] = []
    for version in versions:
        language_of = {repo: language for language, repos in version.items() for repo in repos}
        fresh = {repo: lang for repo, lang in language_of.items() if repo not in seen}
        ranked = global_order(seed, (repo.value for repo in fresh))
        by_value = {repo.value: repo for repo in fresh}
        order.extend((by_value[value], fresh[by_value[value]]) for value in ranked)
        seen.update(fresh)
    return tuple(order)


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
    ) -> None:
        if target < 1:
            raise ContractViolation(f"target must be at least 1, got {target}")
        self._lists = lists
        self._evaluate = evaluate
        self._stores = stores
        self._progress = progress
        self._logger = logger
        self._seed = seed
        self._target = target
        self._members = tuple(members)

    def run(self, options: StageOptions) -> RunSummary:
        order = walk_order(self._seed, self._lists())
        positions = {repo: index for index, (repo, _) in enumerate(order, start=1)}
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
                self._final_pass(order[:index], decisions, positions)
                continue
            if index >= len(order):
                self._logger.info(
                    f"list exhausted: {self._eligible(order, decisions)} approved of {self._target}"
                )
                self._write_roster(tuple(r for r, _ in order), decisions, positions)
                return summary
            size = self._target - self._eligible(order[:index], decisions)
            batch = order[index : index + size]
            walked = self._evaluate_units(list(batch), positions, options)
            summary = _merged(summary, walked)
            if walked.has_failures:
                return summary
            index += len(batch)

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
        )
        return runner.run(
            units, lambda name: self._work(*units[name], positions[units[name][0]], attempts=1)
        )

    def _work(self, repo: RepoId, language: Language, position: int, *, attempts: int) -> None:
        verdict = self._evaluate(repo, language)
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
        )
        rows = [
            CriterionEvaluationRecord(repo, rq, o.code, o.state, o.detail, o.value, o.threshold)
            for rq, outcomes in verdict.outcomes.items()
            for o in outcomes.values()
        ]
        self._stores.evaluations.replace_matching(
            lambda item: item.repo_id == repo and item.criterion_version == CRITERION_VERSION, rows
        )
        # a decisão vai por último: é ela que o percurso relê ao retomar
        self._stores.decisions.replace_matching(lambda item: item.repo_id == repo, [record])

    def _final_pass(
        self,
        walked: Sequence[tuple[RepoId, Language]],
        decisions: Mapping[RepoId, FunnelDecisionRecord],
        positions: Mapping[RepoId, int],
    ) -> None:
        for repo, language in walked:
            record = decisions.get(repo)
            if record is not None and record.retryable:
                self._work(repo, language, positions[repo], attempts=record.attempts + 1)

    def _decisions(self) -> dict[RepoId, FunnelDecisionRecord]:
        return {record.repo_id: record for record in self._stores.decision_reader.read_all()}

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
        shares = split_round_robin(approved, self._members)
        for member in self._members:
            self._stores.repositories[member].overwrite(
                _roster_record(item, member, positions[item.repo_id]) for item in shares[member]
            )
        self._logger.info(
            f"roster: {len(approved)} approved; "
            + ", ".join(f"{m.value}={len(shares[m])}" for m in self._members)
        )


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
