"""Testes do DependencyCruiserExtractor.

A fixture ``dependency_cruiser.json`` é uma redução da saída ``--output-type json`` do
dependency-cruiser 18.x (modules, dependencies, summary). Incerteza: os campos extras
reais (``valid``, ``rules``, ``instability`` ...) foram omitidos, e ``resolved`` de
dependência não resolvida pode vir diferente do ``module``. A fixture tem 1 destino fora
da raiz (``../shared/outside.ts``): 1 caminho descartado.
"""

import json
from pathlib import Path

import pytest

from revarq.adapters.extractors.dependency_cruiser_extractor import (
    DEFAULT_TYPESCRIPT_VERSION,
    DependencyCruiserExtractor,
)
from revarq.adapters.extractors.npx_prefix import npx_prefix
from revarq.domain.errors import PermanentError
from revarq.domain.models.file_edge import FileEdge
from revarq.ports.command_runner import CommandResult
from tests.fakes.fake_command_runner import FakeCommandRunner

_FIXTURE = Path(__file__).parents[3] / "fixtures" / "extractors" / "dependency_cruiser.json"
_ROOT = Path("/work/repo")
_BASE_ARGS = (
    "npx",
    "--yes",
    "--prefix",
    npx_prefix(),
    "-p",
    "typescript@5.9.3",
    "-p",
    "dependency-cruiser@18.5.0",
    "--",
    "dependency-cruiser",
    "--no-config",
    "--output-type",
    "json",
    "--do-not-follow",
    "node_modules",
    "--exclude",
    "(^|/)node_modules/",
    "--ts-pre-compilation-deps",
)


def _fixture_result() -> CommandResult:
    return CommandResult(_FIXTURE.read_text(encoding="utf-8"), "")


def _extractor(runner: FakeCommandRunner) -> DependencyCruiserExtractor:
    return DependencyCruiserExtractor(runner, "npx", "18.5.0", 900.0)


def test_command_without_tsconfig() -> None:
    runner = FakeCommandRunner([_fixture_result()])

    _extractor(runner).extract(_ROOT, ("src/index.ts",))

    assert runner.calls == [((*_BASE_ARGS, "."), _ROOT, 900.0, None)]


def test_command_with_tsconfig() -> None:
    runner = FakeCommandRunner([_fixture_result()])

    _extractor(runner).extract(_ROOT, ("tsconfig.json", "src/index.ts"))

    assert runner.calls[0][0] == (*_BASE_ARGS, "--ts-config", "tsconfig.json", ".")


def test_only_local_resolved_dependencies_become_edges() -> None:
    runner = FakeCommandRunner([_fixture_result()])

    extraction = _extractor(runner).extract(_ROOT, ())

    assert extraction.tool == "dependency-cruiser 18.5.0 (typescript 5.9.3)"
    assert extraction.edges == (
        FileEdge("src/index.ts", "src/types.ts"),
        FileEdge("src/index.ts", "src/util.ts"),
        FileEdge("src/util.ts", "src/types.ts"),
    )


@pytest.mark.parametrize(
    "stdout",
    ["not json", "[]", '{"modules": 1}', '{"modules": [1]}', '{"modules": [{"source": 1}]}'],
)
def test_invalid_output_is_a_permanent_error(stdout: str) -> None:
    runner = FakeCommandRunner([CommandResult(stdout, "")])

    with pytest.raises(PermanentError):
        _extractor(runner).extract(_ROOT, ())


def test_invalid_dependency_entry_is_a_permanent_error() -> None:
    document = {"modules": [{"source": "a.ts", "dependencies": ["x"]}]}
    runner = FakeCommandRunner([CommandResult(json.dumps(document), "")])

    with pytest.raises(PermanentError):
        _extractor(runner).extract(_ROOT, ())


def test_typescript_version_is_configurable() -> None:
    runner = FakeCommandRunner([_fixture_result()])
    extractor = DependencyCruiserExtractor(
        runner, "npx", "18.5.0", 900.0, typescript_version="5.8.2"
    )

    extraction = extractor.extract(_ROOT, ())

    assert "typescript@5.8.2" in runner.calls[0][0]
    assert extraction.tool == "dependency-cruiser 18.5.0 (typescript 5.8.2)"


def test_default_typescript_version_is_not_the_native_rewrite() -> None:
    assert DEFAULT_TYPESCRIPT_VERSION == "5.9.3"


def test_no_typescript_sources_analysed_is_a_permanent_error() -> None:
    document = {"modules": [{"source": "src/index.js", "dependencies": []}]}
    runner = FakeCommandRunner([CommandResult(json.dumps(document), "")])

    with pytest.raises(PermanentError, match="analysed no TypeScript files"):
        _extractor(runner).extract(_ROOT, ("src/index.ts",))


@pytest.mark.parametrize("tracked", [(), ("src/index.js", "types.d.ts"), ("README.md",)])
def test_guard_does_not_fire_without_tracked_typescript(tracked: tuple[str, ...]) -> None:
    document = {"modules": [{"source": "src/index.js", "dependencies": []}]}
    runner = FakeCommandRunner([CommandResult(json.dumps(document), "")])

    assert _extractor(runner).extract(_ROOT, tracked).edges == ()


def test_every_npm_dependency_type_is_excluded() -> None:
    def dependency(kind: str, target: str) -> dict[str, object]:
        return {"resolved": target, "dependencyTypes": [kind], "module": target}

    document = {
        "modules": [
            {
                "source": "src/a.ts",
                "dependencies": [
                    dependency("npm-dev", "src/dev.ts"),
                    dependency("npm-peer", "src/peer.ts"),
                    dependency("npm-no-pkg", "src/nopkg.ts"),
                    dependency("local", "src/b.ts"),
                ],
            }
        ]
    }
    runner = FakeCommandRunner([CommandResult(json.dumps(document), "")])

    extraction = _extractor(runner).extract(_ROOT, ("src/a.ts",))

    assert extraction.edges == (FileEdge("src/a.ts", "src/b.ts"),)


def test_tsconfig_that_extends_a_missing_package_is_retried_without_ts_config() -> None:
    error = PermanentError(
        "npx exited with 1: error TS6053: File '@react-native/typescript-config/tsconfig.json' "
        "not found."
    )
    runner = FakeCommandRunner([error, _fixture_result()])

    _extractor(runner).extract(_ROOT, ("tsconfig.json", "src/index.ts"))

    assert [call[0] for call in runner.calls] == [
        (*_BASE_ARGS, "--ts-config", "tsconfig.json", "."),
        (*_BASE_ARGS, "."),
    ]


def test_other_failures_with_a_tsconfig_are_not_retried() -> None:
    runner = FakeCommandRunner([PermanentError("npx exited with 1: out of memory")])

    with pytest.raises(PermanentError, match="out of memory"):
        _extractor(runner).extract(_ROOT, ("tsconfig.json", "src/index.ts"))

    assert len(runner.calls) == 1


def test_retry_keeps_the_projects_own_paths_and_drops_only_extends(tmp_path: Path) -> None:
    (tmp_path / "tsconfig.json").write_text(
        '{\n  // alias\n  "extends": "@react-native/typescript-config/tsconfig.json",\n'
        '  "compilerOptions": {\n    "paths": {\n      "#/*": ["./src/*"], /* x */\n'
        "    },\n  },\n}\n",
        encoding="utf-8",
    )
    seen: list[str] = []

    def second(args: object, cwd: Path) -> CommandResult:
        seen.append((cwd / "tsconfig.revarq.json").read_text(encoding="utf-8"))
        return _fixture_result()

    runner = FakeCommandRunner([PermanentError("npx exited with 1: error TS6053: x"), second])

    _extractor(runner).extract(tmp_path, ("tsconfig.json", "src/index.ts"))

    assert runner.calls[1][0] == (*_BASE_ARGS, "--ts-config", "tsconfig.revarq.json", ".")
    assert json.loads(seen[0]) == {"compilerOptions": {"paths": {"#/*": ["./src/*"]}}}
    assert not (tmp_path / "tsconfig.revarq.json").exists()
