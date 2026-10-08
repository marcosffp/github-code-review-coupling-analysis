"""A etapa ``validate-diff-local`` montada com memória e git real, para os testes."""

from collections.abc import Mapping, Sequence

from revarq.adapters.extractors.git_commit_diff_lister import GitCommitDiffLister
from revarq.adapters.runner.subprocess_runner import SubprocessRunner
from revarq.application.stage_options import StageOptions
from revarq.application.stages.validate_diff_local import STAGE, ValidateDiffLocal
from revarq.application.unit_of_work import RunSummary
from revarq.domain.models.diff_local_record import DiffLocalRecord
from revarq.domain.models.frozen_layout import FrozenLayout
from revarq.domain.models.language import Language
from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.pull_request_file_record import PullRequestFileRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.sampling.seeded_sampler import SeededSampler
from revarq.factories.frozen_layout_factory import FrozenLayoutFactory
from revarq.ports.rename_resolver import RenameResolver
from tests.fakes.contract_builders import repository
from tests.fakes.diff_local_fakes import (
    EdgeTransform,
    ReferenceSnapshotExtractor,
    StaticLayouts,
    WorkTreeCheckout,
)
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.pr_edge_builders import pr_edge_row, pr_edge_rows_without_production
from tests.fakes.pr_edge_harness import real_extractor, real_rename_resolver
from tests.fakes.pr_edge_world import PrEdgeWorld
from tests.fakes.regex_import_lister import RegexImportLister
from tests.fakes.synchronized_ports import SharedPorts, synchronized_reader, synchronized_writer

__all__ = ["DiffLocalHarness", "edge_rows_of", "layout_of"]

_TIMEOUT = 60.0
_NO_PRODUCTION = frozenset({9})


def layout_of(world: PrEdgeWorld) -> FrozenLayout:
    """O layout congelado do mundo, construído da árvore do último snapshot."""
    return (
        FrozenLayoutFactory().for_language(world.language).build(world.tree.root, world.tree.files)
    )


def edge_rows_of(world: PrEdgeWorld) -> list[PullRequestEdgeRecord]:
    """``pr_arestas`` do mundo: ``ok`` para todos os PRs, menos o que só mexe em teste."""
    name = world.repo.full_name
    return [
        pr_edge_rows_without_production(pr.pr_id, name)
        if pr.pr_id in _NO_PRODUCTION
        else pr_edge_row(pr.pr_id, name)
        for pr in world.pull_requests
    ]


class DiffLocalHarness:
    def __init__(  # noqa: PLR0913 - opções de teste, todas nomeadas
        self,
        worlds: Sequence[PrEdgeWorld],
        *,
        size: int = 100,
        seed: int = 42,
        transform: EdgeTransform | None = None,
        pull_requests: Sequence[PullRequestRecord] | None = None,
        files: Sequence[PullRequestFileRecord] | None = None,
        edge_rows: Sequence[PullRequestEdgeRecord] | None = None,
        layouts: Mapping[RepoId, FrozenLayout] | None = None,
        languages: Mapping[RepoId, Language] | None = None,
        renames: RenameResolver | None = None,
    ) -> None:
        self.worlds = list(worlds)
        by_language = dict(languages or {})
        self.roster = InMemoryRecords(
            [
                repository(w.repo.full_name, language=by_language.get(w.repo, w.language))
                for w in self.worlds
            ]
        )
        self.pull_requests: InMemoryRecords[PullRequestRecord] = InMemoryRecords(
            pull_requests
            if pull_requests is not None
            else [p for w in worlds for p in w.pull_requests]
        )
        self.files: InMemoryRecords[PullRequestFileRecord] = InMemoryRecords(
            files if files is not None else [f for w in worlds for f in w.files]
        )
        self.edges: InMemoryRecords[PullRequestEdgeRecord] = InMemoryRecords(
            edge_rows if edge_rows is not None else [r for w in worlds for r in edge_rows_of(w)]
        )
        self.rows: InMemoryRecords[DiffLocalRecord] = InMemoryRecords()
        shared = SharedPorts()
        self.progress = shared.progress
        self.logger = shared.inner_logger
        self.checkout = WorkTreeCheckout({w.repo: w.repo_dir for w in self.worlds})
        self.full = ReferenceSnapshotExtractor(RegexImportLister(), transform)
        local, _ = real_extractor(RegexImportLister())
        self.summaries: list[str] = []
        chosen = dict(layouts) if layouts is not None else {w.repo: layout_of(w) for w in worlds}
        self.stage = ValidateDiffLocal(
            roster_reader=self.roster,
            pull_request_reader=self.pull_requests,
            file_reader=self.files,
            edge_reader=self.edges,
            layouts=StaticLayouts(chosen),
            checkout=self.checkout,
            extractors=lambda _language: self.full,
            local_extractor=local,
            diff_lister=GitCommitDiffLister(SubprocessRunner(), "git", _TIMEOUT),
            rename_resolver=renames if renames is not None else real_rename_resolver(),
            rows_reader=synchronized_reader(self.rows),
            rows_writer=synchronized_writer(self.rows),
            progress=shared.progress,
            logger=shared.logger,
            sampler=SeededSampler(seed),
            size=size,
            summary_writer=self.summaries.append,
        )

    def run(self, **options: object) -> RunSummary:
        return self.stage.run(StageOptions(**options))  # type: ignore[arg-type]

    def by_pr(self) -> dict[tuple[str, int], DiffLocalRecord]:
        return {(row.repo_id.value, row.pr_id): row for row in self.rows.read_all()}

    def status_of(self, repo: RepoId) -> ProgressStatus | None:
        return self.progress.status_of(STAGE, repo.value)
