"""Etapa 6: agrega as arestas de cada release em acoplamento por módulo."""

from collections.abc import Iterable
from dataclasses import dataclass, field

from revarq.application.checked_selection import select_checked_starters
from revarq.application.extracted_edges import ExtractedEdges
from revarq.application.release_lookup import ReleaseLookup
from revarq.application.roster import RepositoryRoster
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
        """Processa as releases dos titulares selecionados por ``options``."""
        plan = self._plan(options)
        extracted = self._load_edges(options)
        runner = UnitOfWorkRunner(
            self.STAGE, self._progress, options.skip_policy(self._progress), self._logger
        )
        return runner.run(plan.units(), lambda unit: self._work(unit, plan, extracted))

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
        found = extracted.at(release.repo_id, release.commit_sha)
        if found is None:
            raise PermanentError(
                f"edges not extracted for {unit} ({release.commit_sha}); run revarq-extract-edges"
            )
        extractor = _extractor_name(release.repo_id, found, extracted)
        language = self._inputs.roster.language_of(release.repo_id)
        snapshot = self._source.cache_for(language).get(release.repo_id, release.commit_sha)
        coupling = module_coupling(snapshot, _file_edges(found))
        self._write(release, extractor, coupling)

    def _write(
        self, release: ReleaseRecord, extractor: str, coupling: dict[str, ModuleCoupling]
    ) -> None:
        records = [_record(release, extractor, module, found) for module, found in coupling.items()]
        self._coupling.replace_matching(
            lambda record: (
                record.repo_id == release.repo_id and record.release_index == release.release_index
            ),
            records,
        )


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
