"""Etapa 5: extrai as dependências entre arquivos de produção de cada commit."""

from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field

from revarq.application.checked_selection import select_checked_starters
from revarq.application.commits_to_extract import commits_to_extract
from revarq.application.release_lookup import ReleaseLookup
from revarq.application.roster import RepositoryRoster
from revarq.application.snapshot_coupling import production_edges
from revarq.application.snapshot_source import SnapshotSource
from revarq.application.stage_options import StageOptions
from revarq.application.unit_error import as_unit_error
from revarq.application.unit_of_work import RunSummary, UnitOfWorkRunner
from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.models.edge_record import EdgeRecord
from revarq.domain.models.extraction import Extraction
from revarq.domain.models.language import Language
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.rules.production_files import production_files_for
from revarq.ports.dependency_extractor import DependencyExtractor
from revarq.ports.progress_store import ProgressStore
from revarq.ports.run_logger import RunLogger
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["EdgeInputs", "ExtractEdges"]


@dataclass(frozen=True, slots=True)
class EdgeInputs:
    """O que a etapa lê: repositórios, releases e PRs."""

    roster: RepositoryRoster
    releases: ReleaseLookup
    pull_requests: RecordReader[PullRequestRecord]


@dataclass(frozen=True, slots=True)
class _Target:
    repo: RepoId
    sha: Sha


@dataclass(slots=True)
class _Plan:
    """Unidades da execução; ``broken`` são repositórios sem como listar os commits."""

    targets: dict[str, _Target] = field(default_factory=dict)
    broken: dict[str, str] = field(default_factory=dict)

    def units(self) -> list[str]:
        return [*self.targets, *self.broken]


class ExtractEdges:
    """Uma unidade por commit (``repo@sha``): extrai, filtra e grava as arestas.

    Só os titulares já checados pela etapa 3 (``checked_starters``) são processados. Os reservas
    só entram na amostra depois de promovidos, e extrair commits de repositórios que talvez
    nunca sejam usados custaria checkouts e execuções do extrator sem retorno. Titular
    selecionado sem checagem é pulado e registrado.
    """

    STAGE = "extract-edges"

    def __init__(  # noqa: PLR0913 - dependências da etapa, uma por porta
        self,
        inputs: EdgeInputs,
        edges: RecordWriter[EdgeRecord],
        source: SnapshotSource,
        extractors: Callable[[Language], DependencyExtractor],
        *,
        progress: ProgressStore,
        logger: RunLogger,
    ) -> None:
        self._inputs = inputs
        self._edges = edges
        self._source = source
        self._extractors = extractors
        self._progress = progress
        self._logger = logger

    def run(self, options: StageOptions) -> RunSummary:
        """Processa os commits dos titulares selecionados por ``options``."""
        plan = self._plan(options)
        batch_writer = getattr(self._edges, "replace_matching_many", None)
        if callable(batch_writer):
            return self._run_batched(plan, options, batch_writer)
        runner = UnitOfWorkRunner(
            self.STAGE, self._progress, options.skip_policy(self._progress), self._logger
        )
        return runner.run(plan.units(), lambda unit: self._work(unit, plan))

    def _run_batched(
        self, plan: _Plan, options: StageOptions, batch_writer: Callable[..., None]
    ) -> RunSummary:
        if plan.broken:
            runner = UnitOfWorkRunner(
                self.STAGE, self._progress, options.skip_policy(self._progress), self._logger
            )
            return runner.run(plan.units(), lambda unit: self._work(unit, plan))
        policy = options.skip_policy(self._progress)
        grouped: defaultdict[RepoId, list[tuple[str, _Target]]] = defaultdict(list)
        for unit, target in plan.targets.items():
            grouped[target.repo].append((unit, target))
        completed: list[str] = []
        skipped: list[str] = []
        failed: list[str] = []
        for items in grouped.values():
            skipped_units = {unit for unit, _ in items if policy.should_skip(self.STAGE, unit)}
            skipped.extend(skipped_units)
            pending = [(unit, target) for unit, target in items if unit not in skipped_units]
            records: list[EdgeRecord] = []
            successful: list[tuple[str, _Target]] = []
            for unit, target in pending:
                try:
                    with as_unit_error(unit):
                        records.extend(self._records_for(unit, target))
                    successful.append((unit, target))
                except (PermanentError, ContractViolation) as error:
                    self._logger.failure(unit, str(error))
                    self._progress.mark(self.STAGE, unit, ProgressStatus.FAILURE, str(error))
                    failed.append(unit)
            if successful:
                shas = {target.sha for _, target in successful}
                repo = successful[0][1].repo
                batch_writer(
                    lambda record, repo=repo, shas=shas: (
                        record.repo_id == repo and record.commit_sha in shas
                    ),
                    records,
                )
                for unit, _ in successful:
                    self._progress.mark(self.STAGE, unit, ProgressStatus.OK)
                    completed.append(unit)
        return RunSummary(tuple(completed), tuple(skipped), tuple(failed))

    def _plan(self, options: StageOptions) -> _Plan:
        plan = _Plan()
        by_repo = _group_by_repo(self._inputs.pull_requests.read_all())
        for record in select_checked_starters(self._inputs.roster, options, self._logger):
            self._add_repository(plan, record.repo_id, by_repo.get(record.repo_id, ()))
        return plan

    def _add_repository(self, plan: _Plan, repo: RepoId, prs: Sequence[PullRequestRecord]) -> None:
        try:
            shas = commits_to_extract(self._inputs.releases.of(repo), prs)
        except ContractViolation as violation:
            plan.broken[f"{repo}@unlisted"] = f"{repo}: {violation}; fix releases_Pn.csv"
            return
        for sha in shas:
            plan.targets[f"{repo}@{sha}"] = _Target(repo, sha)

    def _work(self, unit: str, plan: _Plan) -> None:
        if unit in plan.broken:
            raise PermanentError(plan.broken[unit])
        with as_unit_error(unit):
            self._extract(unit, plan.targets[unit])

    def _extract(self, unit: str, target: _Target) -> None:
        records = self._records_for(unit, target)
        self._write(target, records)

    def _records_for(self, unit: str, target: _Target) -> list[EdgeRecord]:
        language = self._inputs.roster.language_of(target.repo)
        snapshot = self._source.take(language, target.repo, target.sha)
        extraction = production_edges(
            snapshot, self._extractors(language), production_files_for(language)
        )
        if extraction.unresolved > 0:
            self._logger.info(f"{unit}: {extraction.unresolved} unresolved imports")
        return list(_records(target, extraction))

    def _write(self, target: _Target, records: Iterable[EdgeRecord]) -> None:
        self._edges.replace_matching(
            lambda record: record.repo_id == target.repo and record.commit_sha == target.sha,
            records,
        )


def _records(target: _Target, extraction: Extraction) -> Iterable[EdgeRecord]:
    return [
        EdgeRecord(target.repo, target.sha, edge.source, edge.target, extraction.tool)
        for edge in sorted(set(extraction.edges))
    ]


def _group_by_repo(
    prs: Iterable[PullRequestRecord],
) -> dict[RepoId, list[PullRequestRecord]]:
    grouped: defaultdict[RepoId, list[PullRequestRecord]] = defaultdict(list)
    for pr in prs:
        grouped[pr.repo_id].append(pr)
    return dict(grouped)
