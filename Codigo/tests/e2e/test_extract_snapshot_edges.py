"""``revarq-extract-snapshot-edges`` de ponta a ponta: ``Container`` real e repositórios git reais.

Cada repositório tem dois commits (dois snapshots) em ``tmp_path``. O checkout é o ``git checkout``
do SHA do snapshot no repositório de origem. Os extratores são falsos nos limites: eles resolvem
os imports com os resolvedores puros (``PythonImportResolver`` e ``TsImportResolver``, com um
listador de imports por regex), no lugar do grimp e do dependency-cruiser.

NÃO verificado aqui: grimp e dependency-cruiser reais (Node não está disponível offline).
"""

import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from revarq.adapters.runner.subprocess_runner import SubprocessRunner
from revarq.adapters.storage.contract_loader import CsvContractLoader
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.modules import MODULES_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.adapters.storage.schemas.snapshot_edges import (
    SNAPSHOT_EDGES_SCHEMA,
    SNAPSHOT_MODULES_SCHEMA,
    UNRESOLVED_IMPORTS_SCHEMA,
)
from revarq.adapters.storage.schemas.snapshots import SNAPSHOTS_SCHEMA
from revarq.adapters.vcs.git.git_cli_checkout import GitCliCheckout
from revarq.cli.extract_snapshot_edges import main
from revarq.domain.errors import PermanentError
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.snapshot_extraction import SnapshotExtraction, UnresolvedImport
from revarq.domain.models.snapshot_record import SnapshotRecord
from revarq.domain.rules.python_import_resolver import PythonImportResolver
from revarq.domain.rules.ts_import_resolver import TsImportResolver, config_paths
from revarq.domain.validation.default_rules import default_validation_rules
from revarq.domain.validation.validation_report import validate
from revarq.factories.container import Container, ContainerOverrides
from revarq.factories.storage_factory import StorageFactory
from revarq.ports.snapshot_extractor import SnapshotExtractor
from tests.fakes.app_config_builders import build_app_config
from tests.fakes.contract_builders import repository
from tests.fakes.git_repository import commit_files, git, init_repository, needs_git
from tests.fakes.module_builders import module_row
from tests.fakes.regex_import_lister import RegexImportLister

pytestmark = needs_git

_MEMBER = Member.P5
_PY = RepoId("acme", "pylib")
_TS = RepoId("acme", "tsmono")
_PY_V1 = {
    "src/pylib/__init__.py": "",
    "src/pylib/cli.py": "from pylib.api import views\n",
    "src/pylib/api/__init__.py": "",
    "src/pylib/api/views.py": "import os\n",
}
_PY_V2 = {
    "src/pylib/api/views.py": "from pylib import cli\nfrom pylib.missing import x\n",
    "src/pylib/db/__init__.py": "",
    "src/pylib/db/models.py": "from ..api import views\nfrom ... import nothing\n",
    "tests/test_cli.py": "from pylib import cli\n",
}
_TS_V1 = {
    "package.json": json.dumps({"workspaces": ["packages/*"]}),
    "packages/core/package.json": json.dumps({"name": "@acme/core", "main": "src/index.ts"}),
    "packages/core/src/index.ts": "export const a = 1;\n",
    "packages/ui/package.json": json.dumps(
        {"name": "@acme/ui", "imports": {"#util": "./src/util.ts"}}
    ),
    "packages/ui/src/util.ts": "",
    "packages/ui/src/button.ts": "import { a } from '@acme/core';\nimport '#util';\n",
}
_TS_V2 = {
    "packages/ui/src/button.ts": (
        "import { a } from '@acme/core';\nimport '#util';\nimport '@acme/core/missing';\n"
        "import React from 'react';\nimport '@/ghost';\n"
    ),
}
_WHEN = datetime(2024, 1, 1, tzinfo=UTC)


class _PythonTool:
    def extract(self, root: Path, files: tuple[str, ...]) -> SnapshotExtraction:
        resolver = PythonImportResolver(files)
        edges: list[FileEdge] = []
        unresolved: list[UnresolvedImport] = []
        for path in files:
            if not resolver.is_source(path):
                continue
            result = resolver.out_edges(path, (root / path).read_bytes())
            edges.extend(result.edges())
            unresolved.extend(UnresolvedImport(path, u.kind, u.example) for u in result.unresolved)
        return SnapshotExtraction("fake-grimp 1", tuple(edges), tuple(unresolved))


class _TypeScriptTool:
    def extract(self, root: Path, files: tuple[str, ...]) -> SnapshotExtraction:
        configs = {path: (root / path).read_text(encoding="utf-8") for path in config_paths(files)}
        resolver = TsImportResolver(files, configs)
        lister = RegexImportLister()
        edges: list[FileEdge] = []
        unresolved: list[UnresolvedImport] = []
        for path in files:
            if not path.endswith(".ts"):
                continue
            text = (root / path).read_text(encoding="utf-8")
            result = resolver.resolve_all(path, lister.list_imports({path: text})[path])
            edges.extend(result.edges())
            unresolved.extend(UnresolvedImport(path, u.kind, u.example) for u in result.unresolved)
        return SnapshotExtraction("fake-cruiser 1", tuple(edges), tuple(unresolved))


class _GitCheckout:
    """Faz ``git checkout`` do SHA no repositório de origem, como o real faz no clone."""

    def __init__(self, origins: dict[RepoId, Path], work: Path) -> None:
        self._origins = origins
        self._git = GitCliCheckout(SubprocessRunner(), work, "git", 60.0)

    def checkout(self, repo: RepoId, sha: Sha) -> Path:
        path = self._origins[repo]
        try:
            git(path, "checkout", "-q", "--detach", sha.value)
        except subprocess.CalledProcessError as error:
            raise PermanentError(f"unknown commit {sha.value}") from error
        return path

    def tracked_files(self, path: Path) -> tuple[str, ...]:
        return self._git.tracked_files(path)


def _snapshot(repo: RepoId, window: int, sha: str | None) -> SnapshotRecord:
    end = _WHEN.replace(month=window)
    if sha is None:
        return SnapshotRecord(repo, window, end, None, None, "no commit yet")
    return SnapshotRecord(repo, window, end, Sha(sha), end, None)


class _Run:
    def __init__(self, directory: Path, adapter: str, monkeypatch: pytest.MonkeyPatch) -> None:
        directory.mkdir()
        self.config = build_app_config(directory, _MEMBER, adapter)
        self.config_file = directory / "revarq.toml"
        origins = {}
        shas: dict[RepoId, tuple[str, str]] = {}
        for repo, first, second in ((_PY, _PY_V1, _PY_V2), (_TS, _TS_V1, _TS_V2)):
            origin = init_repository(directory / "origins" / repo.name)
            one = commit_files(origin, first)
            two = commit_files(origin, second)
            origins[repo] = origin
            shas[repo] = (one, two)
        extractors: dict[Language, SnapshotExtractor] = {
            Language.PYTHON: _PythonTool(),
            Language.TYPESCRIPT: _TypeScriptTool(),
        }
        overrides = ContainerOverrides(
            checkout=_GitCheckout(origins, directory / "work"),
            snapshot_extractors=lambda language: extractors[language],
        )
        monkeypatch.setattr(
            "revarq.cli.common.Container", lambda loaded: Container(loaded, {}, overrides)
        )
        self.backend = StorageFactory().create(adapter, self.config.run.data_dir)
        suffix = _MEMBER.value
        self.backend.writer(REPOS_SCHEMA, suffix).overwrite(
            [
                repository(_PY.full_name, member=_MEMBER, language=Language.PYTHON),
                repository(_TS.full_name, member=_MEMBER, language=Language.TYPESCRIPT),
            ]
        )
        self.backend.writer(SNAPSHOTS_SCHEMA, suffix).overwrite(
            [
                _snapshot(_PY, 1, shas[_PY][0]),
                _snapshot(_PY, 2, None),
                _snapshot(_PY, 3, shas[_PY][1]),
                _snapshot(_TS, 1, shas[_TS][0]),
                _snapshot(_TS, 3, shas[_TS][1]),
            ]
        )
        self.backend.writer(MODULES_SCHEMA, suffix).overwrite(
            [
                module_row("core", _PY.full_name, root="src/pylib"),
                module_row(
                    "pylib.api",
                    _PY.full_name,
                    root="src/pylib/api",
                    rule=ModuleRule.PYTHON_SUBPACKAGE,
                ),
                module_row(
                    "pylib.db",
                    _PY.full_name,
                    root="src/pylib/db",
                    rule=ModuleRule.PYTHON_SUBPACKAGE,
                ),
                module_row(
                    "packages/core",
                    _TS.full_name,
                    root="packages/core",
                    rule=ModuleRule.TS_WORKSPACE_PACKAGE,
                ),
                module_row(
                    "packages/ui",
                    _TS.full_name,
                    root="packages/ui",
                    rule=ModuleRule.TS_WORKSPACE_PACKAGE,
                ),
            ]
        )

    def command(self, *options: str) -> int:
        return main(["--config", str(self.config_file), *options])

    def cells[R](self, schema: Schema[R]) -> list[tuple[str, ...]]:
        records = self.backend.reader(schema, _MEMBER.value).read_all()
        return [tuple(schema.encode(record).values()) for record in records]

    def data(self) -> list[list[tuple[str, ...]]]:
        return [
            self.cells(SNAPSHOT_EDGES_SCHEMA),
            self.cells(UNRESOLVED_IMPORTS_SCHEMA),
            self.cells(SNAPSHOT_MODULES_SCHEMA),
        ]


@pytest.fixture(params=["csv", "sqlite"])
def finished(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> _Run:
    run = _Run(tmp_path / "run", request.param, monkeypatch)
    assert run.command() == 0
    return run


def _edges(run: _Run, repo: RepoId, window: int) -> list[tuple[str, str, str, str, str]]:
    return sorted(
        (e.source_file, e.target_file, e.source_module or "", e.target_module or "", e.kind.value)
        for e in run.backend.reader(SNAPSHOT_EDGES_SCHEMA, _MEMBER.value).read_all()
        if e.repo_id == repo and e.window == window
    )


def _log(run: _Run, repo: RepoId, window: int) -> dict[str, tuple[int, tuple[str, ...]]]:
    return {
        row.kind.value: (row.count, row.examples)
        for row in run.backend.reader(UNRESOLVED_IMPORTS_SCHEMA, _MEMBER.value).read_all()
        if row.repo_id == repo and row.window == window
    }


def test_python_edges_carry_the_module_of_each_end_and_skip_tests(finished: _Run) -> None:
    assert _edges(finished, _PY, 1) == [
        ("src/pylib/cli.py", "src/pylib/api/views.py", "core", "pylib.api", "entre")
    ]
    assert _edges(finished, _PY, 3) == [
        ("src/pylib/api/views.py", "src/pylib/__init__.py", "pylib.api", "core", "entre"),
        ("src/pylib/api/views.py", "src/pylib/cli.py", "pylib.api", "core", "entre"),
        ("src/pylib/cli.py", "src/pylib/api/views.py", "core", "pylib.api", "entre"),
        ("src/pylib/db/models.py", "src/pylib/api/views.py", "pylib.db", "pylib.api", "entre"),
    ]


def test_python_unresolved_imports_are_logged_for_every_snapshot(finished: _Run) -> None:
    assert _log(finished, _PY, 1) == {
        "alias": (0, ()),
        "externo": (0, ()),
        "workspace": (0, ()),
    }
    workspace = _log(finished, _PY, 3)["workspace"]
    assert workspace[0] == 1
    assert workspace[1] == ("...",)


def test_typescript_aliases_hash_imports_and_workspace_names_become_edges(finished: _Run) -> None:
    assert _edges(finished, _TS, 1) == [
        (
            "packages/ui/src/button.ts",
            "packages/core/src/index.ts",
            "packages/ui",
            "packages/core",
            "entre",
        ),
        (
            "packages/ui/src/button.ts",
            "packages/ui/src/util.ts",
            "packages/ui",
            "packages/ui",
            "intra",
        ),
    ]


def test_typescript_unresolved_imports_are_split_by_kind(finished: _Run) -> None:
    log = _log(finished, _TS, 3)

    assert log["workspace"] == (1, ("@acme/core/missing",))
    assert log["alias"] == (1, ("@/ghost",))
    assert log["externo"] == (1, ("react",))


def test_the_module_counts_use_the_frozen_layout_in_every_snapshot(finished: _Run) -> None:
    counts = {
        (row.repo_id.value, row.window, row.module): row.file_count
        for row in finished.backend.reader(SNAPSHOT_MODULES_SCHEMA, _MEMBER.value).read_all()
    }

    assert counts[("acme__pylib", 1, "pylib.db")] == 0
    assert counts[("acme__pylib", 3, "pylib.db")] == 2
    assert counts[("acme__pylib", 3, "core")] == 2


def test_the_empty_window_has_no_rows(finished: _Run) -> None:
    windows = {
        row.window
        for row in finished.backend.reader(SNAPSHOT_MODULES_SCHEMA, _MEMBER.value).read_all()
    }

    assert windows == {1, 3}


def test_the_stored_graph_passes_the_extractability_validation(finished: _Run) -> None:
    loaded = CsvContractLoader(finished.backend).load(_MEMBER, frozenset())
    rules = [
        rule
        for rule in default_validation_rules(None, 1.0)
        if rule.code == "unresolved_ratio_within_limit"
    ]

    assert loaded.violations == ()
    assert validate(loaded.dataset, rules).violations == ()
    strict = default_validation_rules(None, 0.05)
    failing = validate(loaded.dataset, [r for r in strict if r.code == rules[0].code])
    assert [v.key for v in failing.violations] == ["acme__pylib", "acme__tsmono"]


def test_running_again_changes_nothing_and_force_redoes_the_units(finished: _Run) -> None:
    before = finished.data()

    assert finished.command() == 0
    assert finished.data() == before
    assert finished.command("--force") == 0
    assert finished.data() == before


def test_both_adapters_and_any_number_of_jobs_give_the_same_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    results = []
    for name, adapter, jobs in (("a", "csv", "1"), ("b", "sqlite", "1"), ("c", "sqlite", "4")):
        run = _Run(tmp_path / name, adapter, monkeypatch)
        assert run.command("--jobs", jobs) == 0
        results.append(run.data())

    assert results[1] == results[0]
    assert results[2] == results[0]


def test_an_unknown_commit_fails_only_its_unit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = _Run(tmp_path / "bad", "csv", monkeypatch)
    run.backend.writer(SNAPSHOTS_SCHEMA, _MEMBER.value).overwrite(
        [_snapshot(_PY, 1, "f" * 40), _snapshot(_TS, 1, "f" * 40)]
    )

    assert run.command() == 1
    assert run.cells(SNAPSHOT_EDGES_SCHEMA) == []
