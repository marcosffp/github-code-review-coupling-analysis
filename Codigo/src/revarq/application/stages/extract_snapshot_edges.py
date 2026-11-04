"""Etapa ``extract-snapshot-edges``: o grafo de cada snapshot, com o módulo das duas pontas."""

from collections.abc import Callable
from typing import Final

from revarq.application.roster import RepositoryRoster
from revarq.application.stage_options import StageOptions
from revarq.application.stages.collect_snapshots import snapshot_unit
from revarq.application.unit_error import as_unit_error
from revarq.application.unit_of_work import RunSummary, UnitOfWorkRunner
from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.module_summary_record import ModuleSummaryRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.sha import Sha
from revarq.domain.models.snapshot_record import SnapshotRecord
from revarq.domain.rules.snapshot_graph_builder import build_snapshot_graph
from revarq.ports.frozen_layout_source import FrozenLayoutSource
from revarq.ports.progress_store import ProgressStore
from revarq.ports.repository_checkout import RepositoryCheckout
from revarq.ports.run_logger import RunLogger
from revarq.ports.snapshot_extractor import SnapshotExtractor
from revarq.ports.snapshot_graph_store import SnapshotGraphStore
from revarq.ports.storage import RecordReader

__all__ = ["STAGE", "ExtractSnapshotEdges"]

STAGE: Final = "extract-snapshot-edges"
_SEPARATOR: Final = "@"


class ExtractSnapshotEdges:
    """Uma unidade por snapshot com commit (``repo@Wkk``): extrai, atribui módulos e grava.

    Faz o checkout do SHA do snapshot (cadeia de checkout com o portão de rede), roda a extração
    completa da linguagem, aplica o layout congelado por caminho (o mesmo para toda janela) e
    grava arestas, módulos e o registro obrigatório dos não resolvidos. Janela sem commit não é
    unidade. O grupo de paralelismo é o repositório: os snapshots de um repositório seguem em
    série, na ordem das janelas, porque dividem a mesma pasta de checkout.
    """

    def __init__(  # noqa: PLR0913 - uma porta por dependência da etapa
        self,
        *,
        roster_reader: RecordReader[RepositoryRecord],
        snapshots_reader: RecordReader[SnapshotRecord],
        layouts: FrozenLayoutSource,
        checkout: RepositoryCheckout,
        extractors: Callable[[Language], SnapshotExtractor],
        store: SnapshotGraphStore,
        progress: ProgressStore,
        logger: RunLogger,
        module_summaries: RecordReader[ModuleSummaryRecord] | None = None,
    ) -> None:
        self._module_summaries = module_summaries
        self._roster_reader = roster_reader
        self._snapshots_reader = snapshots_reader
        self._layouts = layouts
        self._checkout = checkout
        self._extractors = extractors
        self._store = store
        self._progress = progress
        self._logger = logger

    def run(self, options: StageOptions) -> RunSummary:
        """Extrai os snapshots dos repositórios aceitos que ``options`` seleciona."""
        roster = RepositoryRoster(self._roster_reader.read_all())
        plan = self._plan(roster, options)
        runner = UnitOfWorkRunner(
            STAGE,
            self._progress,
            options.skip_policy(self._progress),
            self._logger,
            max_workers=options.jobs,
        )
        return runner.run(
            list(plan), lambda unit: self._work(unit, plan[unit], roster), group_of=_repository_of
        )

    def _plan(self, roster: RepositoryRoster, options: StageOptions) -> dict[str, SnapshotRecord]:
        by_repo: dict[RepoId, list[SnapshotRecord]] = {}
        for row in self._snapshots_reader.read_all():
            if row.sha is not None:
                by_repo.setdefault(row.repo_id, []).append(row)
        plan: dict[str, SnapshotRecord] = {}
        without_modules = self._repositories_without_modules()
        for record in roster.accepted():
            if not options.selects(record.repo_id):
                continue
            if record.repo_id in without_modules:
                self._logger.info(
                    f"{record.repo_id.value}: the frozen layout has no module (S1 is "
                    "INDETERMINADO); no edges to extract, skipped"
                )
                continue
            rows = sorted(by_repo.get(record.repo_id, ()), key=lambda row: row.window)
            if not rows:
                self._logger.info(f"{record.repo_id.value}: no snapshot with a commit; skipped")
            plan.update({snapshot_unit(row.repo_id, row.window): row for row in rows})
        return plan

    def _repositories_without_modules(self) -> set[RepoId]:
        """Repositórios cujo ``define-modules`` rodou e deixou zero módulo: não há o que medir.

        Sem o resumo (``define-modules`` não rodou), o repositório segue para a extração e falha
        com a mensagem que manda rodá-lo.
        """
        if self._module_summaries is None:
            return set()
        return {row.repo_id for row in self._module_summaries.read_all() if row.module_count == 0}

    def _work(self, unit: str, snapshot: SnapshotRecord, roster: RepositoryRoster) -> None:
        with as_unit_error(unit):
            sha = snapshot.sha
            if sha is None:
                raise ContractViolation(f"{unit}: the snapshot has no commit")
            self._extract(snapshot, sha, roster.language_of(snapshot.repo_id))

    def _extract(self, snapshot: SnapshotRecord, sha: Sha, language: Language) -> None:
        repo = snapshot.repo_id
        layout = self._layouts.layout_of(repo, language)
        root = self._checkout.checkout(repo, sha)
        files = self._checkout.tracked_files(root)
        extraction = self._extractors(language).extract(root, files)
        graph = build_snapshot_graph(repo, snapshot.window, extraction, files, layout)
        self._store.save(graph)


def _repository_of(unit: str) -> str:
    return unit.rpartition(_SEPARATOR)[0]
