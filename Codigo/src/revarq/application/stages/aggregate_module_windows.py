"""Etapa ``aggregate-module-windows``: arestas de fronteira por módulo e janela (RQ4)."""

from collections import defaultdict
from dataclasses import dataclass
from typing import Final, Protocol

from revarq.application.roster import RepositoryRoster
from revarq.application.stage_options import StageOptions
from revarq.application.unit_error import as_unit_error
from revarq.application.unit_of_work import RunSummary, UnitOfWorkRunner
from revarq.domain.errors import ContractViolation
from revarq.domain.models.module_record import ModuleRecord
from revarq.domain.models.module_window_record import ModuleWindowRecord
from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.snapshot_edge_record import SnapshotEdgeRecord
from revarq.domain.models.snapshot_module_record import SnapshotModuleRecord
from revarq.domain.models.snapshot_record import SnapshotRecord
from revarq.domain.rules.module_window_boundary import WindowSnapshot, module_window_rows
from revarq.ports.progress_store import ProgressStore
from revarq.ports.run_logger import RunLogger
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["STAGE", "AggregateModuleWindows", "ModuleWindowInputs"]

STAGE: Final = "aggregate-module-windows"
_HINT: Final = (
    "check that define-modules and extract-snapshot-edges ran on the same layout, "
    "and run them again if not"
)


@dataclass(frozen=True, slots=True)
class ModuleWindowInputs:
    """As sete tabelas que a etapa lê."""

    roster: RecordReader[RepositoryRecord]
    snapshots: RecordReader[SnapshotRecord]
    modules: RecordReader[ModuleRecord]
    module_counts: RecordReader[SnapshotModuleRecord]
    edges: RecordReader[SnapshotEdgeRecord]
    pull_requests: RecordReader[PullRequestRecord]
    pr_edges: RecordReader[PullRequestEdgeRecord]


class _HasRepo(Protocol):
    @property
    def repo_id(self) -> RepoId: ...


@dataclass(frozen=True, slots=True)
class _RepositoryData:
    snapshots: tuple[SnapshotRecord, ...] = ()
    modules: tuple[ModuleRecord, ...] = ()
    module_counts: tuple[SnapshotModuleRecord, ...] = ()
    edges: tuple[SnapshotEdgeRecord, ...] = ()
    pull_requests: tuple[PullRequestRecord, ...] = ()
    pr_edges: tuple[PullRequestEdgeRecord, ...] = ()


class AggregateModuleWindows:
    """Uma unidade por repositório (``owner__name``) com snapshots extraídos.

    Lê as tabelas já gravadas (``snapshots``, ``modulos``, ``snapshot_modulos``,
    ``arestas_snapshot``, ``pr_dados`` e ``pr_arestas``) e substitui as linhas do repositório em
    ``modulo_janela``. Repositório sem ``snapshot_modulos`` não tem unidade e é registrado como
    pulado. As tabelas são lidas uma vez por execução; a unidade só calcula, então ``jobs``
    não muda o resultado.
    """

    def __init__(
        self,
        inputs: ModuleWindowInputs,
        writer: RecordWriter[ModuleWindowRecord],
        *,
        progress: ProgressStore,
        logger: RunLogger,
        pr_window_offset: int = 0,
    ) -> None:
        self._pr_window_offset = pr_window_offset
        self._inputs = inputs
        self._writer = writer
        self._progress = progress
        self._logger = logger

    def run(self, options: StageOptions) -> RunSummary:
        """Agrega os repositórios aceitos que ``options`` seleciona."""
        roster = RepositoryRoster(self._inputs.roster.read_all())
        selected = {r.repo_id for r in roster.accepted() if options.selects(r.repo_id)}
        data = self._load(selected)
        plan = self._plan(selected, data)
        runner = UnitOfWorkRunner(
            STAGE,
            self._progress,
            options.skip_policy(self._progress),
            self._logger,
            max_workers=options.jobs,
        )
        return runner.run(list(plan), lambda unit: self._work(plan[unit], data[plan[unit]]))

    def _plan(
        self, selected: set[RepoId], data: dict[RepoId, _RepositoryData]
    ) -> dict[str, RepoId]:
        plan: dict[str, RepoId] = {}
        for repo in sorted(selected, key=lambda repo: repo.value):
            if data[repo].module_counts:
                plan[repo.value] = repo
            else:
                self._logger.info(f"{repo.value}: no extracted snapshot; skipped")
        return plan

    def _load(self, selected: set[RepoId]) -> dict[RepoId, _RepositoryData]:
        inputs = self._inputs
        snapshots = _grouped(inputs.snapshots.read_all(), selected)
        modules = _grouped(inputs.modules.read_all(), selected)
        counts = _grouped(inputs.module_counts.read_all(), selected)
        edges = _grouped(inputs.edges.read_all(), selected)
        pull_requests = _grouped(inputs.pull_requests.read_all(), selected)
        pr_edges = _grouped(inputs.pr_edges.read_all(), selected)
        return {
            repo: _RepositoryData(
                tuple(snapshots[repo]),
                tuple(modules[repo]),
                tuple(counts[repo]),
                tuple(edges[repo]),
                tuple(pull_requests[repo]),
                tuple(pr_edges[repo]),
            )
            for repo in selected
        }

    def _work(self, repo: RepoId, data: _RepositoryData) -> None:
        with as_unit_error(repo.value):
            try:
                rows = module_window_rows(
                    repo,
                    [module.module for module in data.modules],
                    _window_snapshots(data),
                    data.edges,
                    pull_requests=data.pull_requests,
                    pr_edges=data.pr_edges,
                    pr_window_offset=self._pr_window_offset,
                )
            except ContractViolation as violation:
                raise ContractViolation(f"{violation}; {_HINT}") from violation
            self._writer.replace_matching(lambda record: record.repo_id == repo, rows)


def _grouped[R: _HasRepo](records: list[R], selected: set[RepoId]) -> defaultdict[RepoId, list[R]]:
    grouped: defaultdict[RepoId, list[R]] = defaultdict(list)
    for record in records:
        if record.repo_id in selected:
            grouped[record.repo_id].append(record)
    return grouped


def _window_snapshots(data: _RepositoryData) -> list[WindowSnapshot]:
    ends = {snapshot.window: snapshot.window_end for snapshot in data.snapshots}
    counts: defaultdict[int, dict[str, int]] = defaultdict(dict)
    for row in data.module_counts:
        counts[row.window][row.module] = row.file_count
    missing = sorted(set(counts) - set(ends))
    if missing:
        raise ContractViolation(f"windows {missing} have snapshot_modulos but no snapshots row")
    return [WindowSnapshot(window, ends[window], counts[window]) for window in sorted(counts)]
