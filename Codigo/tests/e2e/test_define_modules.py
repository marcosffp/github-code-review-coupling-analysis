"""``revarq-define-modules`` de ponta a ponta, com o ``Container`` real e repositórios git reais.

Cria repositórios git em ``tmp_path``, aponta o índice de snapshots para eles e roda o comando
com cada adaptador de storage. Confere as tabelas, o ``modules.json``, a validação e que csv e
sqlite, e um e várias threads, geram os mesmos dados. Não toca rede nem o GitHub.

Não cobre: a tabela ``snapshots`` real e a etapa que a grava (tarefa 402).
"""

import json
from pathlib import Path

import pytest

from revarq.adapters.runner.subprocess_runner import SubprocessRunner
from revarq.adapters.storage.contract_loader import CsvContractLoader
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.modules import MODULE_SUMMARIES_SCHEMA, MODULES_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.adapters.vcs.git.git_cli_checkout import GitCliCheckout
from revarq.cli.define_modules import main
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.validation.default_rules import default_validation_rules
from revarq.domain.validation.modules_cover_the_layout import ModulesCoverTheLayout
from revarq.domain.validation.no_container_module import NoContainerModule
from revarq.factories.container import Container, ContainerOverrides
from revarq.factories.storage_factory import StorageFactory
from revarq.ports.last_snapshot_index import LastSnapshot
from tests.fakes.app_config_builders import build_app_config
from tests.fakes.contract_builders import repository
from tests.fakes.tree_builders import git_tree, needs_git

pytestmark = needs_git

_MEMBER = Member.P5
_PY = RepoId("acme", "pylib")
_TS = RepoId("acme", "tsmono")
_FLAT = RepoId("acme", "flat")
_SHA = Sha("d" * 40)

_PY_FILES = {
    "pyproject.toml": "",
    "src/pylib/__init__.py": "",
    "src/pylib/cli.py": "",
    "src/pylib/api/__init__.py": "",
    "src/pylib/api/views.py": "",
    "src/pylib/db/__init__.py": "",
    "src/pylib/db/models.py": "",
    "src/pylib/db/tests/test_models.py": "",
    "docs/conf.py": "",
}
_TS_FILES = {
    "package.json": json.dumps({"workspaces": ["packages/*"]}),
    "packages/core/package.json": "{}",
    "packages/core/src/index.ts": "",
    "packages/core/src/graph.ts": "",
    "packages/ui/package.json": "{}",
    "packages/ui/src/button.tsx": "",
    "packages/ui/src/button.test.tsx": "",
}
_FLAT_FILES = {"package.json": "{}", "index.ts": "", "lib/a.ts": ""}


class _Index:
    def last_snapshot(self, repo: RepoId) -> LastSnapshot | None:
        return LastSnapshot(24, _SHA)


class _LocalCheckout:
    """Entrega a pasta já criada de cada repositório, como se fosse o checkout do snapshot."""

    def __init__(self, roots: dict[RepoId, Path], work: Path) -> None:
        self._roots = roots
        self._git = GitCliCheckout(SubprocessRunner(), work, "git", 60.0)

    def checkout(self, repo: RepoId, sha: Sha) -> Path:
        return self._roots[repo]

    def tracked_files(self, path: Path) -> tuple[str, ...]:
        return self._git.tracked_files(path)


class _Run:
    def __init__(self, directory: Path, adapter: str, monkeypatch: pytest.MonkeyPatch) -> None:
        directory.mkdir()
        self.config = build_app_config(directory, _MEMBER, adapter)
        self.config_file = directory / "revarq.toml"
        roots = {repo: directory / "trees" / repo.name for repo in (_PY, _TS, _FLAT)}
        for repo, files in ((_PY, _PY_FILES), (_TS, _TS_FILES), (_FLAT, _FLAT_FILES)):
            git_tree(roots[repo], files)
        overrides = ContainerOverrides(
            checkout=_LocalCheckout(roots, directory / "work"), snapshot_index=_Index()
        )
        monkeypatch.setattr(
            "revarq.cli.common.Container", lambda loaded: Container(loaded, {}, overrides)
        )
        self.backend = StorageFactory().create(adapter, self.config.run.data_dir)
        self.backend.writer(REPOS_SCHEMA, _MEMBER.value).overwrite(
            [
                repository(_PY.full_name, member=_MEMBER, language=Language.PYTHON),
                repository(_TS.full_name, member=_MEMBER, language=Language.TYPESCRIPT),
                repository(_FLAT.full_name, member=_MEMBER, language=Language.TYPESCRIPT),
            ]
        )

    def command(self, *options: str) -> int:
        return main(["--config", str(self.config_file), *options])

    def rows(self) -> list[tuple[str, ...]]:
        return [*self._cells(MODULES_SCHEMA), *self._cells(MODULE_SUMMARIES_SCHEMA)]

    def _cells[R](self, schema: Schema[R]) -> list[tuple[str, ...]]:
        records = self.backend.reader(schema, _MEMBER.value).read_all()
        return [tuple(schema.encode(record).values()) for record in records]

    def files(self) -> dict[str, bytes]:
        folder = self.config.run.data_dir / "modulos"
        return {
            path.relative_to(folder).as_posix(): path.read_bytes()
            for path in sorted(folder.rglob("*.json"))
        }


def _new(tmp_path: Path, name: str, adapter: str, monkeypatch: pytest.MonkeyPatch) -> _Run:
    return _Run(tmp_path / name, adapter, monkeypatch)


@pytest.fixture(params=["csv", "sqlite"])
def finished(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> _Run:
    run = _new(tmp_path, request.param, request.param, monkeypatch)
    assert run.command() == 0
    return run


def test_the_layouts_of_python_and_typescript_repositories_are_stored(finished: _Run) -> None:
    modules = {
        (record.repo_id.value, record.module): (record.root, record.file_count, record.rule.value)
        for record in finished.backend.reader(MODULES_SCHEMA, _MEMBER.value).read_all()
    }

    assert modules == {
        ("acme__pylib", "core"): ("src/pylib", 2, "python_core"),
        ("acme__pylib", "pylib.api"): ("src/pylib/api", 2, "python_subpacote"),
        ("acme__pylib", "pylib.db"): ("src/pylib/db", 2, "python_subpacote"),
        ("acme__tsmono", "packages/core"): ("packages/core", 2, "ts_pacote_workspace"),
        ("acme__tsmono", "packages/ui"): ("packages/ui", 1, "ts_pacote_workspace"),
    }


def test_a_typescript_repository_without_workspace_or_src_has_no_root_module(
    finished: _Run,
) -> None:
    summaries = {
        record.repo_id.value: record
        for record in finished.backend.reader(MODULE_SUMMARIES_SCHEMA, _MEMBER.value).read_all()
    }

    assert summaries["acme__flat"].module_count == 0
    assert summaries["acme__pylib"].module_count == 3
    assert summaries["acme__pylib"].window == 24
    assert summaries["acme__pylib"].sha == _SHA


def test_modules_json_is_written_per_repository(finished: _Run) -> None:
    files = finished.files()

    assert sorted(files) == [
        "acme__flat/modules.json",
        "acme__pylib/modules.json",
        "acme__tsmono/modules.json",
    ]
    document = json.loads(files["acme__tsmono/modules.json"])
    assert [m["modulo"] for m in document["modulos"]] == ["packages/core", "packages/ui"]


def test_the_stored_layout_passes_the_two_validation_rules(finished: _Run) -> None:
    loaded = CsvContractLoader(finished.backend).load(_MEMBER, frozenset())

    assert loaded.violations == ()
    assert ModulesCoverTheLayout().check(loaded.dataset) == []
    assert NoContainerModule().check(loaded.dataset) == []
    codes = {rule.code for rule in default_validation_rules()}
    assert {"modules_cover_the_layout", "no_container_module"} <= codes


def test_running_again_changes_nothing(finished: _Run) -> None:
    before = (finished.rows(), finished.files())

    assert finished.command("--force") == 0

    assert (finished.rows(), finished.files()) == before


def test_both_adapters_and_any_number_of_jobs_give_the_same_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    results = []
    for name, adapter, jobs in (("a", "csv", "1"), ("b", "sqlite", "1"), ("c", "sqlite", "4")):
        run = _new(tmp_path, name, adapter, monkeypatch)
        assert run.command("--jobs", jobs) == 0
        results.append((run.rows(), run.files()))

    assert results[1] == results[0]
    assert results[2] == results[0]


def test_a_repository_that_the_index_does_not_know_fails_only_its_unit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = _new(tmp_path, "missing", "csv", monkeypatch)

    class _OnlyPython:
        def last_snapshot(self, repo: RepoId) -> LastSnapshot | None:
            return LastSnapshot(24, _SHA) if repo == _PY else None

    overrides = ContainerOverrides(
        checkout=_LocalCheckout({_PY: tmp_path / "missing" / "trees" / "pylib"}, tmp_path / "w"),
        snapshot_index=_OnlyPython(),
    )
    monkeypatch.setattr(
        "revarq.cli.common.Container", lambda loaded: Container(loaded, {}, overrides)
    )

    assert run.command() == 1
    modules = run.backend.reader(MODULES_SCHEMA, _MEMBER.value).read_all()
    assert {record.repo_id for record in modules} == {_PY}
