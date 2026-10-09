"""A etapa ``extract-pr-edges`` montada com memória e git real, para os testes unitários."""

from collections.abc import Callable, Mapping

from revarq.adapters.extractors.git_commit_file_lister import GitCommitFileLister
from revarq.adapters.extractors.git_diff_import_extractor import GitDiffImportExtractor
from revarq.adapters.extractors.git_object_reader import GitObjectReader
from revarq.adapters.extractors.git_rename_resolver import GitRenameResolver
from revarq.adapters.extractors.ts_import_lister import ImportLister
from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.adapters.runner.subprocess_bytes_runner import SubprocessBytesRunner
from revarq.adapters.runner.subprocess_runner import SubprocessRunner
from revarq.application.stage_options import StageOptions
from revarq.application.stages.extract_pr_edges import STAGE, ExtractPrEdges
from revarq.application.unit_of_work import RunSummary
from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.pull_request_file_record import PullRequestFileRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repo_id import RepoId
from revarq.factories.frozen_layout_factory import FrozenLayoutFactory
from revarq.ports.diff_import_extractor import DiffImportExtractor
from revarq.ports.rename_resolver import RenameResolver
from revarq.ports.snapshot_tree import SnapshotTree
from tests.fakes.contract_builders import repository
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.fake_snapshot_trees import FakeSnapshotTrees
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.pr_edge_world import PrEdgeWorld
from tests.fakes.regex_import_lister import RegexImportLister

__all__ = ["PrEdgeHarness", "real_extractor", "real_rename_resolver"]

_TIMEOUT = 60.0


def real_extractor(lister: ImportLister) -> tuple[GitDiffImportExtractor, GitCommitFileLister]:
    reader = GitObjectReader(SubprocessRunner(), SubprocessBytesRunner(), "git", _TIMEOUT)
    return GitDiffImportExtractor(reader, lister), GitCommitFileLister(reader)


def real_rename_resolver() -> GitRenameResolver:
    runner = SubprocessRunner()
    reader = GitObjectReader(runner, SubprocessBytesRunner(), "git", _TIMEOUT)
    return GitRenameResolver(runner, reader, "git", _TIMEOUT)


class PrEdgeHarness:
    def __init__(  # noqa: PLR0913 - opções de teste, todas nomeadas
        self,
        world: PrEdgeWorld,
        *,
        lister: ImportLister | None = None,
        extractor: DiffImportExtractor | None = None,
        renames: RenameResolver | None = None,
        trees: Mapping[RepoId, SnapshotTree] | None = None,
        batch_size: int = 50,
        timer: Callable[[], float] | None = None,
    ) -> None:
        real, files = real_extractor(lister if lister is not None else RegexImportLister())
        self.roster = InMemoryRecords([repository(world.repo.full_name, language=world.language)])
        self.pull_requests: InMemoryRecords[PullRequestRecord] = InMemoryRecords(
            world.pull_requests
        )
        self.files: InMemoryRecords[PullRequestFileRecord] = InMemoryRecords(world.files)
        self.edges: InMemoryRecords[PullRequestEdgeRecord] = InMemoryRecords()
        self.progress_rows: InMemoryRecords[ProgressRecord] = InMemoryRecords()
        self.progress = RecordProgressStore(self.progress_rows, self.progress_rows, FakeClock())
        self.logger = FakeRunLogger()
        self.trees = FakeSnapshotTrees(trees if trees is not None else {world.repo: world.tree})
        extra = {} if timer is None else {"timer": timer}
        self.stage = ExtractPrEdges(
            roster_reader=self.roster,
            pull_request_reader=self.pull_requests,
            file_reader=self.files,
            snapshot_trees=self.trees,
            builder_for=FrozenLayoutFactory().for_language,
            extractor=extractor if extractor is not None else real,
            commit_files=files,
            rename_resolver=renames if renames is not None else real_rename_resolver(),
            edges_writer=self.edges,
            pull_request_writer=self.pull_requests,
            progress=self.progress,
            logger=self.logger,
            batch_size=batch_size,
            **extra,
        )

    def run(self, **options: object) -> RunSummary:
        return self.stage.run(StageOptions(**options))  # type: ignore[arg-type]

    def rows(self) -> dict[int, PullRequestEdgeRecord]:
        return {row.pr_id: row for row in self.edges.read_all()}

    def pr_marks(self) -> dict[int, bool | None]:
        return {pr.pr_id: pr.creates_or_removes_module for pr in self.pull_requests.read_all()}

    def status_of(self, pr_id: int, repo: RepoId) -> ProgressStatus | None:
        return self.progress.status_of(STAGE, f"{repo.value}#{pr_id}")
