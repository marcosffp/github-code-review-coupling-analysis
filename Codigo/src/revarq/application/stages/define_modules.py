"""Etapa ``define-modules``: congela o layout de módulos no último snapshot de cada repositório."""

from collections.abc import Callable

from revarq.application.roster import RepositoryRoster
from revarq.application.stage_options import StageOptions
from revarq.application.unit_error import as_unit_error
from revarq.application.unit_of_work import RunSummary, UnitOfWorkRunner
from revarq.domain.models.frozen_layout import FrozenLayout
from revarq.domain.models.language import Language
from revarq.domain.models.module_record import ModuleRecord
from revarq.domain.models.module_summary_record import ModuleSummaryRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.rules.module_census import LayoutCensus, census_of
from revarq.ports.frozen_layout_builder import FrozenLayoutBuilder
from revarq.ports.modules_file_store import ModulesFileStore
from revarq.ports.progress_store import ProgressStore
from revarq.ports.run_logger import RunLogger
from revarq.ports.snapshot_tree import SnapshotTree, SnapshotTreeSource
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["STAGE", "DefineModules"]

STAGE = "define-modules"

_SHARE_PLACES = 4


class DefineModules:
    """Constrói o layout uma vez, a partir da árvore do último snapshot, e o grava.

    A unidade é o repositório. Grava as linhas de ``modulos`` e ``modulos_resumo`` (substituindo
    as anteriores do repositório) e o ``modules.json``. O layout vale para todos os commits
    anteriores, aplicado por caminho.
    """

    def __init__(  # noqa: PLR0913 - uma porta ou regra por dependência da etapa
        self,
        *,
        roster_reader: RecordReader[RepositoryRecord],
        snapshot_trees: SnapshotTreeSource,
        builder_for: Callable[[Language], FrozenLayoutBuilder],
        modules_writer: RecordWriter[ModuleRecord],
        summary_writer: RecordWriter[ModuleSummaryRecord],
        modules_files: ModulesFileStore,
        progress: ProgressStore,
        logger: RunLogger,
    ) -> None:
        self._roster_reader = roster_reader
        self._snapshot_trees = snapshot_trees
        self._builder_for = builder_for
        self._modules_writer = modules_writer
        self._summary_writer = summary_writer
        self._modules_files = modules_files
        self._progress = progress
        self._logger = logger

    def run(self, options: StageOptions) -> RunSummary:
        """Define os módulos dos repositórios aceitos que ``options`` seleciona."""
        roster = RepositoryRoster(self._roster_reader.read_all())
        units = {
            record.repo_id.value: record.language
            for record in roster.accepted()
            if options.selects(record.repo_id)
        }
        runner = UnitOfWorkRunner(
            STAGE,
            self._progress,
            options.skip_policy(self._progress),
            self._logger,
            max_workers=options.jobs,
        )
        return runner.run(list(units), lambda unit: self._define(unit, units[unit]))

    def _define(self, unit: str, language: Language) -> None:
        with as_unit_error(unit):
            repo = RepoId.parse(unit)
            tree = self._snapshot_trees.last_snapshot(repo)
            layout = self._builder_for(language).build(tree.root, tree.files)
            census = census_of(layout, tree.files)
            modules = _module_records(repo, layout, census)
            summary = _summary_record(repo, tree, census)
            self._save(repo, language, modules, summary)

    def _save(
        self,
        repo: RepoId,
        language: Language,
        modules: tuple[ModuleRecord, ...],
        summary: ModuleSummaryRecord,
    ) -> None:
        self._modules_writer.replace_matching(lambda record: record.repo_id == repo, modules)
        self._summary_writer.replace_matching(lambda record: record.repo_id == repo, [summary])
        self._modules_files.write(language, modules, summary)


def _module_records(
    repo: RepoId, layout: FrozenLayout, census: LayoutCensus
) -> tuple[ModuleRecord, ...]:
    counts = dict(census.file_counts)
    return tuple(
        ModuleRecord(repo, module.name, module.root, counts[module.name], module.rule)
        for module in layout.modules
    )


def _summary_record(repo: RepoId, tree: SnapshotTree, census: LayoutCensus) -> ModuleSummaryRecord:
    share = census.largest_share
    return ModuleSummaryRecord(
        repo_id=repo,
        window=tree.window,
        sha=tree.sha,
        module_count=len(census.file_counts),
        production_files=census.production_files,
        unowned_files=census.unowned_files,
        largest_share=None if share is None else round(share, _SHARE_PLACES),
    )
