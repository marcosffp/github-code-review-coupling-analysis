import json
from collections.abc import Mapping
from pathlib import Path

from revarq.adapters.modules.python_frozen_layout import PythonFrozenLayout
from revarq.adapters.modules.ts_frozen_layout import TsFrozenLayout
from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.application.stage_options import StageOptions
from revarq.application.stages.define_modules import STAGE, DefineModules
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.module_record import ModuleRecord
from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.models.module_summary_record import ModuleSummaryRecord
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.models.sha import Sha
from revarq.ports.frozen_layout_builder import FrozenLayoutBuilder
from revarq.ports.snapshot_tree import SnapshotTree
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.fake_snapshot_trees import FakeSnapshotTrees, InMemoryModulesFiles
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.tree_builders import plain_tree

_PY = RepoId("acme", "pylib")
_TS = RepoId("acme", "tsmono")
_SHA = Sha("c" * 40)

_PY_FILES: Mapping[str, str] = {
    "src/pylib/__init__.py": "",
    "src/pylib/cli.py": "",
    "src/pylib/api/__init__.py": "",
    "src/pylib/api/views.py": "",
    "src/pylib/db/__init__.py": "",
    "src/pylib/db/models.py": "",
    "src/pylib/db/tests/test_models.py": "",
    "tests/test_cli.py": "",
}
_TS_FILES: Mapping[str, str] = {
    "package.json": json.dumps({"workspaces": ["packages/*"]}),
    "packages/core/package.json": "{}",
    "packages/core/src/index.ts": "",
    "packages/ui/package.json": "{}",
    "packages/ui/src/button.tsx": "",
}


def _builder_for(language: Language) -> FrozenLayoutBuilder:
    return PythonFrozenLayout() if language is Language.PYTHON else TsFrozenLayout()


def _tree(base: Path, name: str, files: Mapping[str, str], window: int = 24) -> SnapshotTree:
    root = base / name
    return SnapshotTree(window, _SHA, root, plain_tree(root, files))


def _repository(repo: RepoId, language: Language, status: RepositoryStatus) -> RepositoryRecord:
    return RepositoryRecord(repo, Member.P1, language, status)


class _Harness:
    def __init__(self, base: Path, trees: Mapping[RepoId, SnapshotTree] | None = None) -> None:
        self.trees = FakeSnapshotTrees(
            trees
            if trees is not None
            else {
                _PY: _tree(base, "py", _PY_FILES),
                _TS: _tree(base, "ts", _TS_FILES),
            }
        )
        self.roster = InMemoryRecords(
            [
                _repository(_PY, Language.PYTHON, RepositoryStatus.STARTER),
                _repository(_TS, Language.TYPESCRIPT, RepositoryStatus.RESERVE),
                _repository(RepoId("acme", "rejected"), Language.PYTHON, RepositoryStatus.REJECTED),
            ]
        )
        self.modules: InMemoryRecords[ModuleRecord] = InMemoryRecords()
        self.summaries: InMemoryRecords[ModuleSummaryRecord] = InMemoryRecords()
        self.files = InMemoryModulesFiles()
        progress_records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
        self.progress = RecordProgressStore(progress_records, progress_records, FakeClock())
        self.logger = FakeRunLogger()
        self.stage = DefineModules(
            roster_reader=self.roster,
            snapshot_trees=self.trees,
            builder_for=_builder_for,
            modules_writer=self.modules,
            summary_writer=self.summaries,
            modules_files=self.files,
            progress=self.progress,
            logger=self.logger,
        )

    def modules_of(self, repo: RepoId) -> dict[str, tuple[str, int, ModuleRule]]:
        return {
            record.module: (record.root, record.file_count, record.rule)
            for record in self.modules.read_all()
            if record.repo_id == repo
        }

    def summary_of(self, repo: RepoId) -> ModuleSummaryRecord:
        (summary,) = [r for r in self.summaries.read_all() if r.repo_id == repo]
        return summary


def test_stage_name() -> None:
    assert STAGE == "define-modules"


def test_writes_the_frozen_python_layout_of_the_last_snapshot(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)

    summary = harness.stage.run(StageOptions())

    assert summary.completed == (_PY.value, _TS.value)
    assert harness.modules_of(_PY) == {
        "core": ("src/pylib", 2, ModuleRule.PYTHON_CORE),
        "pylib.api": ("src/pylib/api", 2, ModuleRule.PYTHON_SUBPACKAGE),
        "pylib.db": ("src/pylib/db", 2, ModuleRule.PYTHON_SUBPACKAGE),
    }


def test_writes_the_workspace_layout_of_a_typescript_monorepo(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)

    harness.stage.run(StageOptions())

    assert harness.modules_of(_TS) == {
        "packages/core": ("packages/core", 1, ModuleRule.TS_WORKSPACE_PACKAGE),
        "packages/ui": ("packages/ui", 1, ModuleRule.TS_WORKSPACE_PACKAGE),
    }


def test_the_summary_keeps_the_snapshot_and_the_statistics(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)

    harness.stage.run(StageOptions())

    assert harness.summary_of(_PY) == ModuleSummaryRecord(
        repo_id=_PY,
        window=24,
        sha=_SHA,
        module_count=3,
        production_files=6,
        unowned_files=0,
        largest_share=0.3333,
    )


def test_the_modules_file_gets_the_same_records_as_the_tables(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)

    harness.stage.run(StageOptions())

    language, modules, summary = harness.files.written[_PY]
    assert language is Language.PYTHON
    assert {record.module for record in modules} == set(harness.modules_of(_PY))
    assert summary == harness.summary_of(_PY)


def test_rejected_repositories_are_not_processed(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)

    harness.stage.run(StageOptions())

    assert sorted(repo.value for repo in harness.trees.asked) == [_PY.value, _TS.value]


def test_only_selects_the_repository(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)

    summary = harness.stage.run(StageOptions(only=frozenset({_TS})))

    assert summary.completed == (_TS.value,)
    assert harness.modules_of(_PY) == {}


def test_resume_skips_completed_units_and_force_redoes_them(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)
    harness.stage.run(StageOptions())

    resumed = harness.stage.run(StageOptions())
    forced = harness.stage.run(StageOptions(force=True))

    assert resumed.skipped == (_PY.value, _TS.value)
    assert forced.completed == (_PY.value, _TS.value)
    assert len(harness.modules.read_all()) == 5


def test_a_rerun_replaces_the_layout_of_the_repository(tmp_path: Path) -> None:
    harness = _Harness(tmp_path)
    harness.stage.run(StageOptions())
    smaller = {k: v for k, v in _PY_FILES.items() if not k.startswith("src/pylib/db")}
    harness.trees = FakeSnapshotTrees({_PY: _tree(tmp_path, "py2", smaller, window=23)})
    harness.stage = DefineModules(
        roster_reader=harness.roster,
        snapshot_trees=harness.trees,
        builder_for=_builder_for,
        modules_writer=harness.modules,
        summary_writer=harness.summaries,
        modules_files=harness.files,
        progress=harness.progress,
        logger=harness.logger,
    )

    harness.stage.run(StageOptions(only=frozenset({_PY}), force=True))

    assert set(harness.modules_of(_PY)) == {"core", "pylib.api"}
    assert harness.summary_of(_PY).window == 23
    assert len(harness.modules_of(_TS)) == 2


def test_a_repository_without_a_snapshot_fails_only_its_unit(tmp_path: Path) -> None:
    harness = _Harness(tmp_path, {_PY: _tree(tmp_path, "py", _PY_FILES)})

    summary = harness.stage.run(StageOptions())

    assert summary.failed == (_TS.value,)
    assert summary.completed == (_PY.value,)
    assert harness.logger.failures[0][0] == _TS.value


def test_a_broken_manifest_fails_only_its_unit(tmp_path: Path) -> None:
    broken = _tree(tmp_path, "ts", {"package.json": "{not json", "src/a/x.ts": ""})
    harness = _Harness(tmp_path, {_PY: _tree(tmp_path, "py", _PY_FILES), _TS: broken})

    summary = harness.stage.run(StageOptions())

    assert summary.failed == (_TS.value,)
    assert harness.modules_of(_TS) == {}


def test_a_repository_without_modules_is_recorded_with_zero_modules(tmp_path: Path) -> None:
    flat = _tree(tmp_path, "flat", {"package.json": "{}", "index.ts": "", "lib/a.ts": ""})
    harness = _Harness(tmp_path, {_PY: _tree(tmp_path, "py", _PY_FILES), _TS: flat})

    summary = harness.stage.run(StageOptions())

    assert summary.completed == (_PY.value, _TS.value)
    assert harness.modules_of(_TS) == {}
    assert harness.summary_of(_TS).module_count == 0
    assert harness.summary_of(_TS).largest_share is None


def test_several_jobs_give_the_same_records_as_one(tmp_path: Path) -> None:
    serial = _Harness(tmp_path / "serial")
    parallel = _Harness(tmp_path / "parallel")

    serial.stage.run(StageOptions(jobs=1))
    parallel.stage.run(StageOptions(jobs=4))

    def logical(harness: _Harness) -> list[tuple[object, ...]]:
        return sorted(
            (r.repo_id.value, r.module, r.root, r.file_count, r.rule.value)
            for r in harness.modules.read_all()
        )

    assert logical(parallel) == logical(serial)
    assert {s.repo_id.value for s in parallel.summaries.read_all()} == {_PY.value, _TS.value}
