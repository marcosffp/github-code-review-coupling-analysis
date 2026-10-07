"""Etapa 7: calcula o ΔI dos PRs da amostra de ΔI."""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field

from revarq.application.checked_selection import select_checked_starters
from revarq.application.extracted_edges import ExtractedEdges
from revarq.application.parallel_groups import merge_summaries, run_groups
from revarq.application.pull_request_delta import (
    missing_modules,
    pull_request_delta,
    touched_instability,
)
from revarq.application.roster import RepositoryRoster
from revarq.application.skip_policy import SkipPolicy
from revarq.application.snapshot_source import SnapshotSource
from revarq.application.stage_options import StageOptions
from revarq.application.unit_error import as_unit_error
from revarq.application.unit_of_work import RunSummary, UnitOfWorkRunner
from revarq.domain.errors import PermanentError
from revarq.domain.models.calculation_status import CalculationStatus
from revarq.domain.models.delta_record import DeltaRecord
from revarq.domain.models.edge_record import EdgeRecord
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repo_id import RepoId
from revarq.ports.progress_store import ProgressStore
from revarq.ports.run_logger import RunLogger
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["ComputeDelta", "DeltaInputs"]

_PARENT = "parent"
_MERGE = "merge"


@dataclass(frozen=True, slots=True)
class DeltaInputs:
    """O que a etapa lê: repositórios, PRs e as arestas da etapa 5."""

    roster: RepositoryRoster
    pull_requests: RecordReader[PullRequestRecord]
    edges: RecordReader[EdgeRecord]


@dataclass(slots=True)
class _Plan:
    """Unidades da execução; ``broken`` são PRs repetidos em ``pr_dados``."""

    pull_requests: dict[str, PullRequestRecord] = field(default_factory=dict)
    broken: dict[str, str] = field(default_factory=dict)

    def units(self) -> list[str]:
        return [*self.pull_requests, *self.broken]


class ComputeDelta:
    """Uma unidade por PR da amostra (``repo#pr_id``): ΔI entre o pai e o merge.

    Só os titulares já checados pela etapa 3 (``checked_starters``) são processados. Os
    reservas só entram na amostra depois de promovidos, e a etapa 5 também só extrai os
    titulares checados. Titular selecionado sem checagem é pulado e registrado.

    Um commit extraído sem arestas é calculado normalmente (o ΔI costuma ficar
    indefinido e vira ``falha`` registrada). Um commit que a etapa 5 não extraiu grava a
    ``falha`` e deixa a unidade falha, para ser recalculada na próxima execução.
    """

    STAGE = "compute-delta"

    def __init__(
        self,
        inputs: DeltaInputs,
        deltas: RecordWriter[DeltaRecord],
        source: SnapshotSource,
        *,
        progress: ProgressStore,
        logger: RunLogger,
    ) -> None:
        self._inputs = inputs
        self._deltas = deltas
        self._source = source
        self._progress = progress
        self._logger = logger

    def run(self, options: StageOptions) -> RunSummary:
        """Processa os PRs da amostra dos titulares selecionados por ``options``.

        Com ``jobs`` > 1, os repositórios rodam em paralelo e os PRs de um mesmo repositório
        seguem em série, na ordem do plano. O resumo sai na ordem do plano.
        """
        plan = self._plan(options)
        extracted = self._load_edges(options)
        batch_writer = getattr(self._deltas, "replace_matching_many", None)
        if callable(batch_writer) and not plan.broken:
            return self._run_batched(plan, options, extracted, batch_writer)
        runner = UnitOfWorkRunner(
            self.STAGE,
            self._progress,
            options.skip_policy(self._progress),
            self._logger,
            max_workers=options.jobs,
        )
        return runner.run(
            plan.units(), lambda unit: self._work(unit, plan, extracted), group_of=_repo_of
        )

    def _run_batched(
        self,
        plan: _Plan,
        options: StageOptions,
        extracted: ExtractedEdges,
        batch_writer: Callable[..., None],
    ) -> RunSummary:
        policy = options.skip_policy(self._progress)
        outcomes = run_groups(
            _pull_requests_by_repo(plan),
            lambda items: self._run_repository(items, policy, extracted, batch_writer),
            options.jobs,
            name=f"revarq-{self.STAGE}",
        )
        return merge_summaries(outcomes)

    def _run_repository(
        self,
        items: list[tuple[str, PullRequestRecord]],
        policy: SkipPolicy,
        extracted: ExtractedEdges,
        batch_writer: Callable[..., None],
    ) -> RunSummary:
        """Calcula o ΔI dos PRs pendentes do repositório e grava tudo de uma vez ao terminar."""
        skipped = {unit for unit, _ in items if policy.should_skip(self.STAGE, unit)}
        records: list[DeltaRecord] = []
        successful: list[tuple[str, PullRequestRecord]] = []
        failed: list[str] = []
        for unit, pr in items:
            if unit in skipped:
                continue
            try:
                with as_unit_error(unit):
                    records.append(self._delta(unit, pr, extracted))
                successful.append((unit, pr))
            except PermanentError as error:
                self._logger.failure(unit, str(error))
                self._progress.mark(self.STAGE, unit, ProgressStatus.FAILURE, str(error))
                failed.append(unit)
        if successful:
            self._write_batch(successful, records, batch_writer)
        return RunSummary(
            tuple(unit for unit, _ in successful),
            tuple(unit for unit, _ in items if unit in skipped),
            tuple(failed),
        )

    def _write_batch(
        self,
        successful: list[tuple[str, PullRequestRecord]],
        records: list[DeltaRecord],
        batch_writer: Callable[..., None],
    ) -> None:
        repo = successful[0][1].repo_id
        prs = {pr.pr_id for _, pr in successful}
        batch_writer(lambda record: record.repo_id == repo and record.pr_id in prs, records)
        for unit, _ in successful:
            self._progress.mark(self.STAGE, unit, ProgressStatus.OK)

    def _load_edges(self, options: StageOptions) -> ExtractedEdges:
        selected = [e for e in self._inputs.edges.read_all() if options.selects(e.repo_id)]
        return ExtractedEdges(self._progress, selected)

    def _plan(self, options: StageOptions) -> _Plan:
        checked = select_checked_starters(self._inputs.roster, options, self._logger)
        starters = {record.repo_id for record in checked}
        plan = _Plan()
        for pr in sorted(self._inputs.pull_requests.read_all(), key=_order):
            if pr.in_delta_sample and pr.repo_id in starters:
                _add(plan, pr)
        return plan

    def _work(self, unit: str, plan: _Plan, extracted: ExtractedEdges) -> None:
        if unit in plan.broken:
            raise PermanentError(plan.broken[unit])
        pr = plan.pull_requests[unit]
        with as_unit_error(unit):
            record = self._delta(unit, pr, extracted)
        self._write(pr, record)

    def _delta(self, unit: str, pr: PullRequestRecord, extracted: ExtractedEdges) -> DeltaRecord:
        pre = extracted.at(pr.repo_id, pr.parent_sha)
        pos = extracted.at(pr.repo_id, pr.merge_commit_sha)
        if pre is None or pos is None:
            self._write(pr, _failed(pr))
            raise PermanentError(_not_extracted(unit, pr, pre is None, pos is None))
        snapshots = self._source.cache_for(self._inputs.roster.language_of(pr.repo_id))
        layout_pre = snapshots.get(pr.repo_id, pr.parent_sha).layout
        layout_pos = snapshots.get(pr.repo_id, pr.merge_commit_sha).layout
        return self._compute(unit, pr, (_files(pre), layout_pre), (_files(pos), layout_pos))

    def _compute(
        self,
        unit: str,
        pr: PullRequestRecord,
        pre: tuple[list[FileEdge], ModuleLayout],
        pos: tuple[list[FileEdge], ModuleLayout],
    ) -> DeltaRecord:
        self._log_missing_modules(unit, pr, pre[1], pos[1])
        record = pull_request_delta(pr, pre[0], pos[0], pre[1], pos[1])
        if record.status is CalculationStatus.FAILURE:
            self._logger.failure(unit, _no_instability(pr, pre, pos))
        return record

    def _log_missing_modules(
        self, unit: str, pr: PullRequestRecord, layout_pre: ModuleLayout, layout_pos: ModuleLayout
    ) -> None:
        sides = {_PARENT: missing_modules(pr, layout_pre), _MERGE: missing_modules(pr, layout_pos)}
        found = [f"{side}: {', '.join(modules)}" for side, modules in sides.items() if modules]
        if found:
            self._logger.info(
                f"{unit}: touched modules missing from the layout: {'; '.join(found)}"
            )

    def _write(self, pr: PullRequestRecord, record: DeltaRecord) -> None:
        self._deltas.replace_matching(
            lambda existing: existing.repo_id == pr.repo_id and existing.pr_id == pr.pr_id,
            [record],
        )


def _repo_of(unit: str) -> str:
    """Repositório de uma unidade ``repo#pr_id``: o grupo que nunca roda ao mesmo tempo."""
    return unit.split("#", 1)[0]


def _pull_requests_by_repo(plan: _Plan) -> list[list[tuple[str, PullRequestRecord]]]:
    """Os PRs do plano agrupados por repositório, na ordem do plano."""
    grouped: defaultdict[RepoId, list[tuple[str, PullRequestRecord]]] = defaultdict(list)
    for unit, pr in plan.pull_requests.items():
        grouped[pr.repo_id].append((unit, pr))
    return list(grouped.values())


def _add(plan: _Plan, pr: PullRequestRecord) -> None:
    unit = f"{pr.repo_id}#{pr.pr_id}"
    if unit in plan.broken or unit in plan.pull_requests:
        plan.pull_requests.pop(unit, None)
        plan.broken[unit] = f"{unit}: duplicate pull request in pr_dados"
        return
    plan.pull_requests[unit] = pr


def _failed(pr: PullRequestRecord) -> DeltaRecord:
    return DeltaRecord(
        pr.repo_id, pr.pr_id, pr.parent_sha, pr.merge_commit_sha, CalculationStatus.FAILURE
    )


def _not_extracted(unit: str, pr: PullRequestRecord, parent: bool, merge: bool) -> str:
    missing = []
    if parent:
        missing.append(f"parent commit {pr.parent_sha}")
    if merge:
        missing.append(f"merge commit {pr.merge_commit_sha}")
    return f"edges not extracted for {unit} ({' and '.join(missing)}); run revarq-extract-edges"


def _no_instability(
    pr: PullRequestRecord,
    pre: tuple[list[FileEdge], ModuleLayout],
    pos: tuple[list[FileEdge], ModuleLayout],
) -> str:
    sides = [
        side
        for side, (edges, layout) in ((_PARENT, pre), (_MERGE, pos))
        if touched_instability(pr, edges, layout) is None
    ]
    return f"no instability defined for the touched modules at {' and '.join(sides)} commit"


def _files(records: tuple[EdgeRecord, ...]) -> list[FileEdge]:
    return [FileEdge(record.source_file, record.target_file) for record in records]


def _order(pr: PullRequestRecord) -> tuple[str, int]:
    return (pr.repo_id.value, pr.pr_id)
