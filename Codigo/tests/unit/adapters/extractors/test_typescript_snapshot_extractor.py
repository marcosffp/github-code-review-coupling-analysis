"""Testes do extrator de snapshot de TypeScript (dependency-cruiser mais o resolvedor puro).

O dependency-cruiser é falso: a saída JSON é roteirizada. O que NÃO é verificado aqui: o
comportamento real do dependency-cruiser, em especial o que ele escreve em ``resolved`` e
``module`` de uma dependência que ``couldNotResolve``; os testes supõem que ``module`` é o
especificador escrito no código (como na saída 18.x documentada).
"""

import json
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from revarq.adapters.extractors.dependency_cruiser_extractor import DependencyCruiserExtractor
from revarq.adapters.extractors.typescript_snapshot_extractor import TypeScriptSnapshotExtractor
from revarq.domain.errors import PermanentError
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.import_edges import UnresolvedKind
from revarq.domain.models.snapshot_extraction import UnresolvedImport
from revarq.ports.command_runner import CommandResult
from tests.fakes.fake_command_runner import FakeCommandRunner
from tests.fakes.tree_builders import plain_tree


def _resolved(target: str, kind: str = "local") -> dict[str, object]:
    return {"resolved": target, "dependencyTypes": [kind], "module": f"./{target}"}


def _unresolved(specifier: str) -> dict[str, object]:
    return {
        "resolved": specifier,
        "couldNotResolve": True,
        "dependencyTypes": ["unknown"],
        "module": specifier,
    }


def _core(name: str) -> dict[str, object]:
    return {"resolved": name, "coreModule": True, "dependencyTypes": ["core"], "module": name}


def _run(
    tmp_path: Path,
    files: dict[str, str],
    modules: Sequence[Mapping[str, object]],
) -> tuple[FakeCommandRunner, "SnapshotRun"]:
    tracked = plain_tree(tmp_path, files)
    runner = FakeCommandRunner([CommandResult(json.dumps({"modules": modules}), "")])
    cruiser = DependencyCruiserExtractor(runner, "npx", "18.5.0", 900.0)
    extraction = TypeScriptSnapshotExtractor(cruiser).extract(tmp_path, tracked)
    return runner, SnapshotRun(extraction.edges, extraction.unresolved, extraction.tool)


class SnapshotRun:
    def __init__(
        self,
        edges: tuple[FileEdge, ...],
        unresolved: tuple[UnresolvedImport, ...] | None,
        tool: str,
    ) -> None:
        self.edges = edges
        self.unresolved = unresolved
        self.tool = tool

    def kinds(self) -> dict[str, tuple[UnresolvedKind, str]]:
        assert self.unresolved is not None
        return {item.source: (item.kind, item.specifier) for item in self.unresolved}


def test_resolved_local_dependencies_are_edges_and_the_log_is_empty(tmp_path: Path) -> None:
    files = {"src/a.ts": "", "src/b.ts": ""}

    _, run = _run(
        tmp_path, files, [{"source": "src/a.ts", "dependencies": [_resolved("src/b.ts")]}]
    )

    assert run.edges == (FileEdge("src/a.ts", "src/b.ts"),)
    assert run.unresolved == ()
    assert run.tool == "dependency-cruiser 18.5.0 (typescript 5.9.3)"


def test_the_command_is_the_one_of_the_full_extractor(tmp_path: Path) -> None:
    files = {"tsconfig.json": "{}", "src/a.ts": ""}

    runner, _ = _run(tmp_path, files, [{"source": "src/a.ts", "dependencies": []}])

    assert runner.calls[0][0][-3:] == ("--ts-config", "tsconfig.json", ".")
    assert len(runner.calls) == 1


def test_an_alias_of_the_nearest_tsconfig_becomes_an_edge(tmp_path: Path) -> None:
    config = '{"compilerOptions": {"baseUrl": ".", "paths": {"@app/*": ["src/*"]}}} '
    files = {
        "tsconfig.json": "{}",
        "packages/web/tsconfig.json": config,
        "packages/web/src/main.ts": "",
        "packages/web/src/lib/util.ts": "",
    }
    modules = [
        {"source": "packages/web/src/main.ts", "dependencies": [_unresolved("@app/lib/util")]}
    ]

    _, run = _run(tmp_path, files, modules)

    assert run.edges == (FileEdge("packages/web/src/main.ts", "packages/web/src/lib/util.ts"),)
    assert run.unresolved == ()


def test_a_hash_import_of_package_json_becomes_an_edge(tmp_path: Path) -> None:
    files = {
        "package.json": json.dumps({"imports": {"#internal/*": "./src/internal/*.ts"}}),
        "src/main.ts": "",
        "src/internal/db.ts": "",
    }
    modules = [{"source": "src/main.ts", "dependencies": [_unresolved("#internal/db")]}]

    _, run = _run(tmp_path, files, modules)

    assert run.edges == (FileEdge("src/main.ts", "src/internal/db.ts"),)


def test_a_workspace_package_without_node_modules_resolves_to_its_entry(tmp_path: Path) -> None:
    files = {
        "package.json": json.dumps({"workspaces": ["packages/*"]}),
        "packages/ui/package.json": json.dumps({"name": "@acme/ui", "main": "src/index.ts"}),
        "packages/ui/src/index.ts": "",
        "packages/ui/src/button.ts": "",
        "apps/web/main.ts": "",
    }
    modules = [
        {
            "source": "apps/web/main.ts",
            "dependencies": [_unresolved("@acme/ui"), _unresolved("@acme/ui/button")],
        }
    ]

    _, run = _run(tmp_path, files, modules)

    assert run.edges == (
        FileEdge("apps/web/main.ts", "packages/ui/src/button.ts"),
        FileEdge("apps/web/main.ts", "packages/ui/src/index.ts"),
    )
    assert run.unresolved == ()


def test_unresolved_imports_are_logged_by_kind_with_their_specifier(tmp_path: Path) -> None:
    files = {
        "tsconfig.json": json.dumps({"compilerOptions": {"paths": {"@x/*": ["nowhere/*"]}}}),
        "packages/ui/package.json": json.dumps({"name": "@acme/ui"}),
        "src/a.ts": "",
        "src/b.ts": "",
        "src/c.ts": "",
    }
    modules = [
        {"source": "src/a.ts", "dependencies": [_unresolved("@acme/ui/missing")]},
        {"source": "src/b.ts", "dependencies": [_unresolved("@x/thing")]},
        {"source": "src/c.ts", "dependencies": [_unresolved("react"), _unresolved("./gone")]},
    ]

    _, run = _run(tmp_path, files, modules)

    assert run.edges == ()
    assert run.unresolved == (
        UnresolvedImport("src/a.ts", UnresolvedKind.WORKSPACE, "@acme/ui/missing"),
        UnresolvedImport("src/b.ts", UnresolvedKind.ALIAS, "@x/thing"),
        UnresolvedImport("src/c.ts", UnresolvedKind.EXTERNAL, "./gone"),
        UnresolvedImport("src/c.ts", UnresolvedKind.EXTERNAL, "react"),
    )


def test_core_modules_and_resolved_npm_packages_are_not_logged(tmp_path: Path) -> None:
    files = {"src/a.ts": ""}
    modules = [
        {
            "source": "src/a.ts",
            "dependencies": [
                _core("fs"),
                _unresolved("node:path"),
                _resolved("node_modules/react/index.js", "npm"),
            ],
        }
    ]

    _, run = _run(tmp_path, files, modules)

    assert run.edges == ()
    assert run.unresolved == ()


def test_a_dependency_that_resolves_to_its_own_file_is_not_an_edge(tmp_path: Path) -> None:
    files = {"src/a.ts": ""}
    modules = [{"source": "src/a.ts", "dependencies": [_resolved("src/a.ts")]}]

    _, run = _run(tmp_path, files, modules)

    assert run.edges == ()


def test_unreadable_or_invalid_configs_are_ignored(tmp_path: Path) -> None:
    files = {"tsconfig.json": "{not json", "src/a.ts": "", "src/b.ts": ""}
    modules = [{"source": "src/a.ts", "dependencies": [_unresolved("./b")]}]

    _, run = _run(tmp_path, files, modules)

    assert run.edges == (FileEdge("src/a.ts", "src/b.ts"),)


def test_a_tracked_config_missing_on_disk_is_ignored(tmp_path: Path) -> None:
    tracked = (*plain_tree(tmp_path, {"src/a.ts": "", "src/b.ts": ""}), "package.json")
    modules = [{"source": "src/a.ts", "dependencies": [_unresolved("./b")]}]
    runner = FakeCommandRunner([CommandResult(json.dumps({"modules": modules}), "")])
    cruiser = DependencyCruiserExtractor(runner, "npx", "18.5.0", 900.0)

    extraction = TypeScriptSnapshotExtractor(cruiser).extract(tmp_path, tracked)

    assert extraction.edges == (FileEdge("src/a.ts", "src/b.ts"),)


def test_a_failure_of_the_tool_is_a_permanent_error(tmp_path: Path) -> None:
    runner = FakeCommandRunner([CommandResult("not json", "")])
    cruiser = DependencyCruiserExtractor(runner, "npx", "18.5.0", 900.0)

    with pytest.raises(PermanentError):
        TypeScriptSnapshotExtractor(cruiser).extract(tmp_path, ())
