"""A estrutura de cada repositório nos 15 snapshots do calendário v1.3, lida das tabelas gravadas.

``collect-snapshots`` (com ``[study] snapshot_grid = "calendar"``) grava ``S_0`` a ``S_14``, e
``extract-snapshot-edges`` as arestas, os arquivos por módulo e a cobertura de parse de cada um.
Daqui saem o ``E_k`` por snapshot, o crescimento ``g_{k+1}`` e o churn, a instabilidade e o ΔI por
módulo e par de snapshots. A janela ``w`` das tabelas de snapshot é o ``S_{w-1}``.
"""

from collections import defaultdict
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Final

from revarq.domain.errors import PermanentError
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.snapshot_coverage_record import SnapshotCoverageRecord
from revarq.domain.models.snapshot_edge_record import SnapshotEdgeKind, SnapshotEdgeRecord
from revarq.domain.models.snapshot_module_record import SnapshotModuleRecord
from revarq.domain.models.snapshot_record import SnapshotRecord
from revarq.domain.study.calendar import STUDY_CALENDAR, StudyCalendar
from revarq.domain.study.module_pairs import ModulePair, SnapshotView, instability_of, module_pair
from revarq.domain.study.windows import snapshot_usable
from revarq.ports.run_logger import RunLogger
from revarq.ports.storage import RecordReader

__all__ = ["RepoSnapshots", "SnapshotTables", "StudyStructureInputs"]

type Renames = Callable[[RepoId, Sha, Sha], Mapping[str, str]]
"""Caminho antigo -> caminho novo dos arquivos renomeados entre dois commits (``git diff -M``)."""

DEFAULT_MIN_PARSED: Final = 0.9


@dataclass(frozen=True, slots=True)
class StudyStructureInputs:
    """Leitores dos consolidados de snapshot e as renomeações; as renomeações são opcionais."""

    snapshots: RecordReader[SnapshotRecord]
    edges: RecordReader[SnapshotEdgeRecord]
    modules: RecordReader[SnapshotModuleRecord]
    coverage: RecordReader[SnapshotCoverageRecord]
    renames: Renames | None = None


@dataclass(frozen=True, slots=True)
class RepoSnapshots:
    """Os snapshots de um repositório indexados por ``k`` (de 0 a ``count + 1``)."""

    shas: Mapping[int, Sha]
    views: Mapping[int, SnapshotView]
    module_of: Callable[[str], str | None]
    modules: tuple[str, ...]

    def edges_at_start(self) -> int | None:
        """``E_0`` do ``S_0``; ``None`` se o snapshot falta ou não vale."""
        view = self.views.get(0)
        return len(view.edges) if view is not None and view.usable else None

    def edges_between(self, calendar: StudyCalendar = STUDY_CALENDAR) -> dict[int, int | None]:
        """``E_k`` de ``S_1`` a ``S_count``; ``None`` se o snapshot falta ou não vale."""
        found: dict[int, int | None] = {}
        for k in range(1, calendar.count + 1):
            view = self.views.get(k)
            found[k] = len(view.edges) if view is not None and view.usable else None
        return found


@dataclass(slots=True)
class SnapshotTables:
    """As quatro tabelas de snapshot lidas uma vez e agrupadas por repositório."""

    inputs: StudyStructureInputs
    logger: RunLogger
    min_parsed_ratio: float = DEFAULT_MIN_PARSED
    _repos: dict[RepoId, RepoSnapshots] = field(default_factory=dict)

    def load(self) -> None:
        inputs = self.inputs
        snapshots: dict[RepoId, dict[int, SnapshotRecord]] = defaultdict(dict)
        for snapshot in inputs.snapshots.read_all():
            snapshots[snapshot.repo_id][snapshot.window - 1] = snapshot
        edges = _by_repo_window(inputs.edges.read_all())
        modules = _by_repo_window(inputs.modules.read_all())
        coverage = {(row.repo_id, row.window): row for row in inputs.coverage.read_all()}
        for repo, by_k in snapshots.items():
            self._repos[repo] = _repo_snapshots(
                repo, by_k, edges, modules, coverage, self.min_parsed_ratio
            )

    def of(self, repo: RepoId) -> RepoSnapshots | None:
        return self._repos.get(repo)

    def pair(
        self, repo: RepoId, module: str, before: int, after: int, snaps: RepoSnapshots
    ) -> ModulePair:
        """O módulo no par ``(S_before, S_after)``, com as renomeações do git se houver."""
        unavailable = SnapshotView(False, frozenset(), frozenset(), {})
        view_before = snaps.views.get(before, unavailable)
        view_after = snaps.views.get(after, unavailable)
        renames = self._renames(repo, snaps, before, after) if view_before.usable else None
        module_of = snaps.module_of
        if renames:
            # um arquivo renomeado que perdeu as arestas no depois só é conhecido pelo nome antigo
            origin = {new: old for old, new in renames.items()}

            def module_of(path: str) -> str | None:
                return snaps.module_of(path) or snaps.module_of(origin.get(path, ""))

        return module_pair(module, view_before, view_after, module_of, renames)

    def final_state(
        self, snaps: RepoSnapshots, module: str, final: int
    ) -> tuple[float | None, int, int] | None:
        """``(I, b, arquivos)`` do módulo no snapshot final, ou ``None`` se ele não vale.

        ``b`` é a fronteira: arestas entre módulos que entram no módulo ou saem dele.
        """
        view = snaps.views.get(final)
        if view is None or not view.usable or view.module_files.get(module, 0) == 0:
            return None
        boundary = sum(
            snaps.module_of(source) == module or snaps.module_of(target) == module
            for source, target in view.edges
        )
        return (
            instability_of(view.edges, module, snaps.module_of),
            boundary,
            view.module_files[module],
        )

    def _renames(
        self, repo: RepoId, snaps: RepoSnapshots, before: int, after: int
    ) -> Mapping[str, str] | None:
        source = self.inputs.renames
        sha_before, sha_after = snaps.shas.get(before), snaps.shas.get(after)
        if source is None or sha_before is None or sha_after is None or sha_before == sha_after:
            return None
        try:
            return source(repo, sha_before, sha_after)
        except PermanentError as error:
            self.logger.info(f"{repo.value}: renames S{before}->S{after} unavailable: {error}")
            return None


def _by_repo_window[T: SnapshotEdgeRecord | SnapshotModuleRecord](
    rows: list[T],
) -> dict[tuple[RepoId, int], list[T]]:
    grouped: dict[tuple[RepoId, int], list[T]] = defaultdict(list)
    for row in rows:
        grouped[(row.repo_id, row.window)].append(row)
    return grouped


def _repo_snapshots(  # noqa: PLR0913, PLR0917 - uma tabela por parâmetro
    repo: RepoId,
    by_k: Mapping[int, SnapshotRecord],
    edges: Mapping[tuple[RepoId, int], list[SnapshotEdgeRecord]],
    modules: Mapping[tuple[RepoId, int], list[SnapshotModuleRecord]],
    coverage: Mapping[tuple[RepoId, int], SnapshotCoverageRecord],
    min_parsed_ratio: float,
) -> RepoSnapshots:
    owner: dict[str, str] = {}
    views: dict[int, SnapshotView] = {}
    shas: dict[int, Sha] = {}
    names: set[str] = set()
    for k, snapshot in sorted(by_k.items()):
        window = k + 1
        rows = edges.get((repo, window), [])
        files = {m.module: m.file_count for m in modules.get((repo, window), [])}
        names.update(files)
        for edge in rows:
            _remember(owner, edge)
        if snapshot.sha is not None:
            shas[k] = snapshot.sha
        between = frozenset(
            (e.source_file, e.target_file) for e in rows if e.kind is SnapshotEdgeKind.BETWEEN
        )
        within = frozenset(
            (e.source_file, e.target_file) for e in rows if e.kind is SnapshotEdgeKind.INTRA
        )
        cover = coverage.get((repo, window))
        usable = (
            snapshot.sha is not None
            and cover is not None
            and snapshot_usable(cover.production_files, cover.parsed_files, min_parsed_ratio)
        )
        views[k] = SnapshotView(usable, between, within, files)
    return RepoSnapshots(shas, views, owner.get, tuple(sorted(names)))


def _remember(owner: dict[str, str], edge: SnapshotEdgeRecord) -> None:
    if edge.source_module is not None:
        owner[edge.source_file] = edge.source_module
    if edge.target_module is not None:
        owner[edge.target_file] = edge.target_module
