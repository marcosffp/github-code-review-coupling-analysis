"""Etapa 6: agrega as arestas de cada release em acoplamento por módulo."""

from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from revarq.application.checked_selection import select_checked_starters
from revarq.application.extracted_edges import ExtractedEdges
from revarq.application.parallel_groups import merge_summaries, run_groups
from revarq.application.release_lookup import ReleaseLookup
from revarq.application.roster import RepositoryRoster
from revarq.application.skip_policy import SkipPolicy
from revarq.application.snapshot_coupling import module_coupling
from revarq.application.snapshot_source import SnapshotSource
from revarq.application.stage_options import StageOptions
from revarq.application.unit_error import as_unit_error
from revarq.application.unit_of_work import RunSummary, UnitOfWorkRunner
from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.metrics.coupling_aggregator import ModuleCoupling
from revarq.domain.models.coupling_record import CouplingRecord
from revarq.domain.models.edge_record import EdgeRecord
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.ports.progress_store import ProgressStore
from revarq.ports.run_logger import RunLogger
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["AggregateCoupling", "CouplingInputs"]


@dataclass(frozen=True, slots=True)
class CouplingInputs:
    """O que a etapa lê: repositórios, releases e as arestas da etapa 5."""

    roster: RepositoryRoster
    releases: ReleaseLookup
    edges: RecordReader[EdgeRecord]


@dataclass(slots=True)
class _Plan:
    """Unidades da execução; ``broken`` são repositórios sem como listar as releases."""

    releases: dict[str, ReleaseRecord] = field(default_factory=dict)
    broken: dict[str, str] = field(default_factory=dict)

    def units(self) -> list[str]:
        return [*self.releases, *self.broken]


class AggregateCoupling:
    """Uma unidade por release (``repo@Rn``): Ca, Ce e I de cada módulo do layout.

    Só os titulares já checados pela etapa 3 (``checked_starters``) são processados. Os
    reservas só entram na amostra depois de promovidos, e a etapa 5 também só extrai os
    titulares checados. Titular selecionado sem checagem é pulado e registrado.

    Um commit extraído sem nenhuma aresta dá Ca = Ce = 0 e I vazio em todos os módulos.
    Um commit que a etapa 5 não extraiu falha a unidade, que é refeita na próxima execução.
    """

    STAGE = "aggregate-coupling"

    def __init__(
        self,
        inputs: CouplingInputs,
        coupling: RecordWriter[CouplingRecord],
        source: SnapshotSource,
        *,
        progress: ProgressStore,
        logger: RunLogger,
    ) -> None:
        self._inputs = inputs
        self._coupling = coupling
        self._source = source
        self._progress = progress
        self._logger = logger

    def run(self, options: StageOptions) -> RunSummary:
        """Processa as releases dos titulares selecionados por ``options``.

        Com ``jobs`` > 1, os repositórios rodam em paralelo e as releases de um mesmo repositório
        seguem em série, na ordem do plano. O resumo sai na ordem do plano.
        """
        plan = self._plan(options)
        extracted = self._load_edges(options)
        batch_writer = getattr(self._coupling, "replace_matching_many", None)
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
            _releases_by_repo(plan),
            lambda items: self._run_repository(items, policy, extracted, batch_writer),
            options.jobs,
            name=f"revarq-{self.STAGE}",
        )
        return merge_summaries(outcomes)

    def _run_repository(
        self,
        items: list[tuple[str, ReleaseRecord]],
        policy: SkipPolicy,
        extracted: ExtractedEdges,
        batch_writer: Callable[..., None],
    ) -> RunSummary:
        """Agrega as releases pendentes do repositório e grava tudo de uma vez ao terminar."""
        skipped = {unit for unit, _ in items if policy.should_skip(self.STAGE, unit)}
        records: list[CouplingRecord] = []
        successful: list[tuple[str, ReleaseRecord]] = []
        failed: list[str] = []
        for unit, release in items:
            if unit in skipped:
                continue
            try:
                with as_unit_error(unit):
                    records.extend(self._records_for(unit, release, extracted))
                successful.append((unit, release))
            except (PermanentError, ContractViolation) as error:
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
        successful: list[tuple[str, ReleaseRecord]],
        records: list[CouplingRecord],
        batch_writer: Callable[..., None],
    ) -> None:
        repo = successful[0][1].repo_id
        releases = {release.release_index for _, release in successful}
        batch_writer(
            lambda record: record.repo_id == repo and record.release_index in releases,
            records,
        )
        for unit, _ in successful:
            self._progress.mark(self.STAGE, unit, ProgressStatus.OK)

    def _load_edges(self, options: StageOptions) -> ExtractedEdges:
        selected = [e for e in self._inputs.edges.read_all() if options.selects(e.repo_id)]
        return ExtractedEdges(self._progress, selected)

    def _plan(self, options: StageOptions) -> _Plan:
        plan = _Plan()
        for record in select_checked_starters(self._inputs.roster, options, self._logger):
            self._add_repository(plan, record.repo_id)
        return plan

    def _add_repository(self, plan: _Plan, repo: RepoId) -> None:
        try:
            releases = self._inputs.releases.of(repo)
        except ContractViolation as violation:
            plan.broken[f"{repo}@unlisted"] = f"{repo}: {violation}; fix releases_Pn.csv"
            return
        for release in releases:
            plan.releases[f"{repo}@{release.release_index}"] = release

    def _work(self, unit: str, plan: _Plan, extracted: ExtractedEdges) -> None:
        if unit in plan.broken:
            raise PermanentError(plan.broken[unit])
        with as_unit_error(unit):
            self._aggregate(unit, plan.releases[unit], extracted)

    def _aggregate(self, unit: str, release: ReleaseRecord, extracted: ExtractedEdges) -> None:
        self._write_records(release, self._records_for(unit, release, extracted))

    def _records_for(
        self, unit: str, release: ReleaseRecord, extracted: ExtractedEdges
    ) -> list[CouplingRecord]:
        found = extracted.at(release.repo_id, release.commit_sha)
        if found is None:
            raise PermanentError(
                f"edges not extracted for {unit} ({release.commit_sha}); run revarq-extract-edges"
            )
        extractor = _extractor_name(release.repo_id, found, extracted)
        language = self._inputs.roster.language_of(release.repo_id)
        snapshot = self._source.cache_for(language).get(release.repo_id, release.commit_sha)
        coupling = module_coupling(snapshot, _file_edges(found))
        return [_record(release, extractor, module, found) for module, found in coupling.items()]

    def _write_records(self, release: ReleaseRecord, records: Iterable[CouplingRecord]) -> None:
        self._coupling.replace_matching(
            lambda record: (
                record.repo_id == release.repo_id and record.release_index == release.release_index
            ),
            records,
        )


def _repo_of(unit: str) -> str:
    """Repositório de uma unidade ``repo@Rn``: o grupo que nunca roda ao mesmo tempo."""
    return unit.split("@", 1)[0]


def _releases_by_repo(plan: _Plan) -> list[list[tuple[str, ReleaseRecord]]]:
    """As releases do plano agrupadas por repositório, na ordem do plano."""
    grouped: defaultdict[RepoId, list[tuple[str, ReleaseRecord]]] = defaultdict(list)
    for unit, release in plan.releases.items():
        grouped[release.repo_id].append((unit, release))
    return list(grouped.values())


def _extractor_name(repo: RepoId, found: tuple[EdgeRecord, ...], extracted: ExtractedEdges) -> str:
    """Extrator das arestas do commit; sem arestas, o de qualquer outro commit do repositório."""
    name = found[0].extractor if found else extracted.extractor_of(repo)
    if name is None:
        raise PermanentError(
            f"no extractor name for {repo}: no edges were recorded at any of its commits"
        )
    return name


def _record(
    release: ReleaseRecord, extractor: str, module: str, coupling: ModuleCoupling
) -> CouplingRecord:
    return CouplingRecord(
        release.repo_id,
        release.release_index,
        release.commit_sha,
        module,
        coupling.afferent,
        coupling.efferent,
        coupling.instability,
        extractor,
    )


def _file_edges(records: Iterable[EdgeRecord]) -> list[FileEdge]:
    return [FileEdge(record.source_file, record.target_file) for record in records]
