import threading
from collections.abc import Mapping
from pathlib import Path

from revarq.adapters.modules.storage_frozen_layout_source import StorageFrozenLayoutSource
from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.application.stage_options import StageOptions
from revarq.application.stages.extract_snapshot_edges import STAGE, ExtractSnapshotEdges
from revarq.domain.errors import PermanentError
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.import_edges import UnresolvedKind
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.models.module_summary_record import ModuleSummaryRecord
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.models.sha import Sha
from revarq.domain.models.snapshot_extraction import SnapshotExtraction, UnresolvedImport
from revarq.domain.models.snapshot_graph import SnapshotGraph
from tests.fakes.contract_builders import snapshot_row
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_local_code import FakeCheckout
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.module_builders import module_row, module_summary

_A = RepoId("acme", "a")
_B = RepoId("acme", "b")
_FILES_NEW = (
    "src/pkg/__init__.py",
    "src/pkg/cli.py",
    "src/pkg/api/__init__.py",
    "src/pkg/api/views.py",
    "tests/test_cli.py",
)
_FILES_OLD = ("src/pkg/__init__.py", "src/pkg/cli.py", "src/pkg/old/legacy.py")
_EDGES = (
    FileEdge("src/pkg/cli.py", "src/pkg/api/views.py"),
    FileEdge("tests/test_cli.py", "src/pkg/cli.py"),
)


class _Extractor:
    def __init__(self, unresolved: bool | None = True, fail_roots: tuple[str, ...] = ()) -> None:
        self._unresolved = unresolved
        self._fail = fail_roots
        self.calls: list[Path] = []
        self._lock = threading.Lock()

    def extract(self, root: Path, files: tuple[str, ...]) -> SnapshotExtraction:
        with self._lock:
            self.calls.append(root)
        if any(part in str(root) for part in self._fail):
            raise PermanentError("tool crashed")
        log = (UnresolvedImport("src/pkg/cli.py", UnresolvedKind.WORKSPACE, "pkg.x"),)
        return SnapshotExtraction("fake 1.0", _EDGES, log if self._unresolved else None)


class _Store:
    def __init__(self) -> None:
        self.graphs: dict[tuple[str, int], SnapshotGraph] = {}
        self._lock = threading.Lock()

    def save(self, graph: SnapshotGraph) -> None:
        with self._lock:
            self.graphs[(graph.repo_id.value, graph.window)] = graph


def _sha(char: str) -> Sha:
    return Sha(char * 40)


class _Harness:
    def __init__(
        self,
        extractor: _Extractor | None = None,
        with_layout: bool = True,
        summaries: list[ModuleSummaryRecord] | None = None,
    ) -> None:
        self.extractor = extractor or _Extractor()
        self.store = _Store()
        self.logger = FakeRunLogger()
        files: Mapping[tuple[RepoId, Sha], tuple[str, ...]] = {
            (repo, _sha(char)): tree
            for repo in (_A, _B)
            for char, tree in (("1", _FILES_OLD), ("2", _FILES_NEW))
        }
        self.checkout = FakeCheckout(files)
        snapshots = [
            snapshot_row(window, repo.full_name, char)
            for repo in (_A, _B)
            for window, char in ((1, "1"), (2, None), (3, "2"))
        ]
        modules = [
            module_row("core", repo.full_name, root="src/pkg", rule=ModuleRule.PYTHON_CORE)
            for repo in (_A, _B)
        ] + [
            module_row(
                "pkg.api", repo.full_name, root="src/pkg/api", rule=ModuleRule.PYTHON_SUBPACKAGE
            )
            for repo in (_A, _B)
        ]
        self.roster = InMemoryRecords(
            [
                RepositoryRecord(_A, Member.P1, Language.PYTHON, RepositoryStatus.STARTER),
                RepositoryRecord(_B, Member.P1, Language.PYTHON, RepositoryStatus.RESERVE),
                RepositoryRecord(
                    RepoId("acme", "rej"), Member.P1, Language.PYTHON, RepositoryStatus.REJECTED
                ),
            ]
        )
        progress_records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
        self.progress = RecordProgressStore(progress_records, progress_records, FakeClock())
        self.stage = ExtractSnapshotEdges(
            roster_reader=self.roster,
            snapshots_reader=InMemoryRecords(snapshots),
            layouts=StorageFrozenLayoutSource(InMemoryRecords(modules if with_layout else [])),
            checkout=self.checkout,
            extractors=lambda _language: self.extractor,
            store=self.store,
            progress=self.progress,
            logger=self.logger,
            module_summaries=None if summaries is None else InMemoryRecords(summaries),
        )


def test_stage_name() -> None:
    assert STAGE == "extract-snapshot-edges"


def test_one_unit_per_snapshot_with_a_commit_and_none_for_empty_windows() -> None:
    harness = _Harness()

    summary = harness.stage.run(StageOptions())

    assert summary.completed == ("acme__a@W01", "acme__a@W03", "acme__b@W01", "acme__b@W03")
    assert summary.failed == ()
    assert sorted(harness.store.graphs) == [
        ("acme__a", 1),
        ("acme__a", 3),
        ("acme__b", 1),
        ("acme__b", 3),
    ]


def test_the_graph_carries_modules_log_and_counts() -> None:
    harness = _Harness()
    harness.stage.run(StageOptions())

    graph = harness.store.graphs[("acme__a", 3)]

    assert [
        (e.source_file, e.target_file, e.source_module, e.target_module, e.kind.value)
        for e in graph.edges
    ] == [("src/pkg/cli.py", "src/pkg/api/views.py", "core", "pkg.api", "entre")]
    assert {e.extractor for e in graph.edges} == {"fake 1.0"}
    assert {u.kind: u.count for u in graph.unresolved} == {
        UnresolvedKind.WORKSPACE: 1,
        UnresolvedKind.ALIAS: 0,
        UnresolvedKind.EXTERNAL: 0,
    }
    assert {m.module: m.file_count for m in graph.modules} == {"core": 2, "pkg.api": 2}


def test_the_frozen_layout_is_applied_by_path_to_an_earlier_snapshot() -> None:
    harness = _Harness()
    harness.stage.run(StageOptions())

    graph = harness.store.graphs[("acme__a", 1)]

    assert {m.module: m.file_count for m in graph.modules} == {"core": 3, "pkg.api": 0}


def test_an_extraction_without_the_unresolved_log_fails_its_unit() -> None:
    harness = _Harness(_Extractor(unresolved=None))

    summary = harness.stage.run(StageOptions())

    assert summary.completed == ()
    assert len(summary.failed) == 4
    assert harness.store.graphs == {}
    assert "unresolved-imports log" in harness.logger.failures[0][1]


def test_a_repository_without_a_layout_fails_only_through_its_units() -> None:
    harness = _Harness(with_layout=False)

    summary = harness.stage.run(StageOptions())

    assert len(summary.failed) == 4
    assert "define-modules" in harness.logger.failures[0][1]


def test_a_repository_with_zero_modules_is_skipped_not_failed() -> None:
    summaries = [
        module_summary("acme/a", module_count=0, production_files=0, largest_share=None),
        module_summary("acme/b"),
    ]
    harness = _Harness(summaries=summaries)

    summary = harness.stage.run(StageOptions())

    assert summary.failed == ()
    assert summary.completed == ("acme__b@W01", "acme__b@W03")
    assert any("acme__a" in line and "no module" in line for line in harness.logger.infos)


def test_without_a_summary_a_missing_layout_still_fails() -> None:
    harness = _Harness(with_layout=False, summaries=[])

    summary = harness.stage.run(StageOptions())

    assert len(summary.failed) == 4


def test_a_tool_failure_fails_one_unit_and_the_next_window_still_runs() -> None:
    harness = _Harness(_Extractor(fail_roots=(str(_sha("1")),)))

    summary = harness.stage.run(StageOptions())

    assert summary.failed == ("acme__a@W01", "acme__b@W01")
    assert summary.completed == ("acme__a@W03", "acme__b@W03")


def test_resume_skips_done_units_and_force_redoes_them() -> None:
    harness = _Harness()
    harness.stage.run(StageOptions())
    before = len(harness.extractor.calls)

    resumed = harness.stage.run(StageOptions())
    forced = harness.stage.run(StageOptions(force=True))

    assert len(resumed.skipped) == 4
    assert len(harness.extractor.calls) == before + 4
    assert len(forced.completed) == 4


def test_only_selects_the_repository() -> None:
    harness = _Harness()

    summary = harness.stage.run(StageOptions(only=frozenset({_B})))

    assert summary.completed == ("acme__b@W01", "acme__b@W03")


def test_jobs_four_give_the_same_graphs_as_one() -> None:
    serial = _Harness()
    serial.stage.run(StageOptions())
    parallel = _Harness()
    parallel.stage.run(StageOptions(jobs=4))

    assert parallel.store.graphs == serial.store.graphs
