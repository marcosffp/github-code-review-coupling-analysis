"""Testes da resolução de imports entre pacotes do workspace no DependencyCruiserExtractor."""

import json
from collections.abc import Collection
from pathlib import Path

import pytest

from revarq.adapters.extractors.dependency_cruiser_extractor import DependencyCruiserExtractor
from revarq.adapters.modules.ts_workspace_packages import WorkspacePackage
from revarq.domain.errors import PermanentError
from revarq.domain.models.extraction import Extraction
from revarq.domain.models.file_edge import FileEdge
from revarq.ports.command_runner import CommandResult
from tests.fakes.fake_command_runner import FakeCommandRunner

_ROOT = Path("/work/repo")
_UI = WorkspacePackage("@acme/ui", "packages/ui", "packages/ui/src/index.ts")
_CORE = WorkspacePackage("core", "packages/core", "packages/core/src/index.ts")
_BARE = WorkspacePackage("bare", "packages/bare", None)
_ANONYMOUS = WorkspacePackage(None, "packages/anon", "packages/anon/src/index.ts")


def _unresolved(module: str) -> dict[str, object]:
    return {
        "resolved": module,
        "couldNotResolve": True,
        "dependencyTypes": ["unknown"],
        "module": module,
    }


def _extract(
    modules: list[dict[str, object]],
    packages: tuple[WorkspacePackage, ...],
    files: tuple[str, ...] = (),
) -> Extraction:
    runner = FakeCommandRunner([CommandResult(json.dumps({"modules": modules}), "")])

    def provide(root: Path, tracked: Collection[str]) -> tuple[WorkspacePackage, ...]:
        assert root == _ROOT
        assert set(tracked) == set(files)
        return packages

    extractor = DependencyCruiserExtractor(runner, "npx", "18.5.0", 900.0, packages=provide)
    return extractor.extract(_ROOT, files)


def _app(*modules: str) -> list[dict[str, object]]:
    return [{"source": "apps/web/main.ts", "dependencies": [_unresolved(m) for m in modules]}]


def test_sibling_package_import_maps_to_its_entry() -> None:
    extraction = _extract(_app("core"), (_CORE,))

    assert extraction.edges == (FileEdge("apps/web/main.ts", "packages/core/src/index.ts"),)
    assert extraction.unresolved == 0


def test_scoped_package_import_maps_to_its_entry() -> None:
    extraction = _extract(_app("@acme/ui"), (_UI,))

    assert extraction.edges == (FileEdge("apps/web/main.ts", "packages/ui/src/index.ts"),)


def test_subpath_uses_the_first_tracked_candidate_in_spec_order() -> None:
    files = (
        "packages/core/src/util.tsx",
        "packages/core/util.ts",
        "packages/core/src/util/index.ts",
    )

    extraction = _extract(_app("core/util"), (_CORE,), files)

    assert extraction.edges == (FileEdge("apps/web/main.ts", "packages/core/src/util.tsx"),)


def test_subpath_falls_back_to_the_package_root_candidates() -> None:
    files = ("packages/core/util/index.ts",)

    extraction = _extract(_app("core/util"), (_CORE,), files)

    assert extraction.edges == (FileEdge("apps/web/main.ts", "packages/core/util/index.ts"),)


def test_scoped_subpath_splits_after_the_package_name() -> None:
    files = ("packages/ui/src/button/index.ts",)

    deep = _extract(_app("@acme/ui/button/deep"), (_UI,), files)
    shallow = _extract(_app("@acme/ui/button"), (_UI,), files)

    assert (deep.edges, deep.unresolved) == ((), 1)
    assert shallow.edges == (FileEdge("apps/web/main.ts", "packages/ui/src/button/index.ts"),)


def test_longest_package_name_wins() -> None:
    inner = WorkspacePackage("core/inner", "packages/inner", "packages/inner/src/index.ts")

    extraction = _extract(_app("core/inner"), (_CORE, inner))

    assert extraction.edges == (FileEdge("apps/web/main.ts", "packages/inner/src/index.ts"),)


def test_name_sharing_only_a_prefix_is_not_a_workspace_package() -> None:
    extraction = _extract(_app("core-utils", "@acme/ui-kit"), (_CORE, _UI))

    assert extraction.edges == ()
    assert extraction.unresolved == 0


def test_package_without_entry_is_dropped_and_counted() -> None:
    extraction = _extract(_app("bare"), (_BARE,))

    assert extraction.edges == ()
    assert extraction.unresolved == 1


def test_the_same_specifier_twice_in_one_file_counts_once() -> None:
    extraction = _extract(_app("bare", "bare", "bare/other"), (_BARE,))

    assert extraction.unresolved == 2


def test_the_same_specifier_in_two_files_counts_twice() -> None:
    modules: list[dict[str, object]] = [
        {"source": "a.ts", "dependencies": [_unresolved("bare")]},
        {"source": "b.ts", "dependencies": [_unresolved("bare")]},
    ]

    assert _extract(modules, (_BARE,)).unresolved == 2


def test_packages_are_read_before_the_tool_runs() -> None:
    runner = FakeCommandRunner([])

    def failing(root: Path, tracked: Collection[str]) -> tuple[WorkspacePackage, ...]:
        raise PermanentError("package.json: invalid JSON")

    extractor = DependencyCruiserExtractor(runner, "npx", "18.5.0", 900.0, packages=failing)

    with pytest.raises(PermanentError, match="invalid JSON"):
        extractor.extract(_ROOT, ())

    assert runner.calls == []


@pytest.mark.parametrize("extension", [".js", ".mjs", ".cjs"])
def test_esm_subpath_extension_is_stripped(extension: str) -> None:
    files = ("packages/ui/src/button.ts",)

    extraction = _extract(_app(f"@acme/ui/button{extension}"), (_UI,), files)

    assert extraction.edges == (FileEdge("apps/web/main.ts", "packages/ui/src/button.ts"),)


@pytest.mark.parametrize(
    "candidate", ["src/util/index.tsx", "src/util/index.mts", "util/index.tsx", "util/index.mts"]
)
def test_index_candidates_include_tsx_and_mts(candidate: str) -> None:
    files = (f"packages/core/{candidate}",)

    extraction = _extract(_app("core/util"), (_CORE,), files)

    assert extraction.edges == (FileEdge("apps/web/main.ts", f"packages/core/{candidate}"),)


def test_index_ts_comes_before_index_tsx() -> None:
    files = ("packages/core/src/util/index.tsx", "packages/core/src/util/index.ts")

    extraction = _extract(_app("core/util"), (_CORE,), files)

    assert extraction.edges == (FileEdge("apps/web/main.ts", "packages/core/src/util/index.ts"),)


def test_workspace_import_from_a_source_outside_the_root_is_counted() -> None:
    modules: list[dict[str, object]] = [
        {"source": "../outside/a.ts", "dependencies": [_unresolved("core")]}
    ]

    extraction = _extract(modules, (_CORE,))

    assert extraction.edges == ()
    assert extraction.unresolved == 1


def test_subpath_without_tracked_candidate_is_dropped_and_counted() -> None:
    extraction = _extract(_app("core/missing"), (_CORE,))

    assert extraction.edges == ()
    assert extraction.unresolved == 1


def test_non_workspace_names_stay_out_and_are_not_counted() -> None:
    extraction = _extract(_app("lodash", "@types/node", "./missing"), (_CORE, _ANONYMOUS))

    assert extraction.edges == ()
    assert extraction.unresolved == 0


def test_resolved_dependencies_are_never_remapped() -> None:
    resolved = {
        "resolved": "node_modules/core/index.js",
        "couldNotResolve": False,
        "dependencyTypes": ["npm"],
        "module": "core",
    }
    modules: list[dict[str, object]] = [{"source": "a.ts", "dependencies": [resolved]}]

    assert _extract(modules, (_CORE,)).edges == ()


def test_self_edges_and_duplicates_are_removed_and_output_is_sorted() -> None:
    modules: list[dict[str, object]] = [
        {"source": "packages/core/src/index.ts", "dependencies": [_unresolved("core")]},
        {
            "source": "apps/web/main.ts",
            "dependencies": [_unresolved("core"), _unresolved("@acme/ui"), _unresolved("core")],
        },
    ]

    extraction = _extract(modules, (_UI, _CORE))

    assert extraction.edges == (
        FileEdge("apps/web/main.ts", "packages/core/src/index.ts"),
        FileEdge("apps/web/main.ts", "packages/ui/src/index.ts"),
    )
    assert extraction.unresolved == 0
