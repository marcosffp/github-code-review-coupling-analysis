import json
from pathlib import Path

import pytest

from revarq.adapters.modules.ts_frozen_layout import TsFrozenLayout
from revarq.domain.errors import PermanentError
from revarq.domain.models.frozen_layout import FrozenLayout
from revarq.domain.models.module_rule import ModuleRule
from tests.fakes.tree_builders import git_tree, needs_git, plain_tree

_MONOREPO: dict[str, str] = {
    "package.json": json.dumps({"workspaces": ["packages/*"]}),
    "packages/core/package.json": "{}",
    "packages/core/src/index.ts": "",
    "packages/core/src/graph.ts": "",
    "packages/core/test/graph.test.ts": "",
    "packages/ui/package.json": "{}",
    "packages/ui/src/button.tsx": "",
    "packages/ui/src/__tests__/button.test.tsx": "",
    "packages/ui/dist/button.js": "",
    "packages/docs/package.json": "{}",
    "packages/docs/guide.md": "",
    "scripts/build.ts": "",
    "tools/lint.ts": "",
}

_SINGLE: dict[str, str] = {
    "package.json": "{}",
    "tsconfig.json": "{}",
    "src/index.ts": "",
    "src/components/button.ts": "",
    "src/components/modal/dialog.ts": "",
    "src/utils/strings.ts": "",
    "src/__tests__/strings.test.ts": "",
    "src/types/globals.d.ts": "",
    "test/e2e.spec.ts": "",
    "jest.config.ts": "",
    "scripts/release.js": "",
}


def _build(root: Path, files: tuple[str, ...]) -> FrozenLayout:
    return TsFrozenLayout().build(root, files)


def _roots(layout: FrozenLayout) -> dict[str, str]:
    return {module.name: module.root for module in layout.modules}


def test_workspace_packages_are_the_modules(tmp_path: Path) -> None:
    layout = _build(tmp_path, plain_tree(tmp_path, _MONOREPO))

    assert _roots(layout) == {"packages/core": "packages/core", "packages/ui": "packages/ui"}
    assert {module.rule for module in layout.modules} == {ModuleRule.TS_WORKSPACE_PACKAGE}
    assert layout.scope == ("packages/core", "packages/docs", "packages/ui")


def test_workspace_files_outside_the_packages_and_non_production_have_no_module(
    tmp_path: Path,
) -> None:
    layout = _build(tmp_path, plain_tree(tmp_path, _MONOREPO))

    assert layout.module_of("packages/core/src/graph.ts") == "packages/core"
    assert layout.module_of("packages/ui/src/button.tsx") == "packages/ui"
    for path in (
        "packages/core/test/graph.test.ts",
        "packages/ui/src/__tests__/button.test.tsx",
        "packages/ui/dist/button.js",
        "packages/docs/guide.md",
        "scripts/build.ts",
        "tools/lint.ts",
    ):
        assert layout.module_of(path) is None, path


def test_a_single_package_uses_the_first_level_folders_under_src(tmp_path: Path) -> None:
    layout = _build(tmp_path, plain_tree(tmp_path, _SINGLE))

    assert _roots(layout) == {
        "core": "src",
        "src/components": "src/components",
        "src/utils": "src/utils",
    }
    assert {module.name: module.rule for module in layout.modules} == {
        "core": ModuleRule.TS_SRC_CORE,
        "src/components": ModuleRule.TS_SRC_DIRECTORY,
        "src/utils": ModuleRule.TS_SRC_DIRECTORY,
    }


def test_a_single_package_never_produces_the_pilot_root_module(tmp_path: Path) -> None:
    layout = _build(tmp_path, plain_tree(tmp_path, _SINGLE))

    assert "<root>" not in {module.name for module in layout.modules}
    assert all(module.root != "." for module in layout.modules)


def test_single_package_ownership_is_unique_and_deepest_wins(tmp_path: Path) -> None:
    layout = _build(tmp_path, plain_tree(tmp_path, _SINGLE))

    assert layout.module_of("src/index.ts") == "core"
    assert layout.module_of("src/components/button.ts") == "src/components"
    assert layout.module_of("src/components/modal/dialog.ts") == "src/components"
    assert layout.module_of("src/utils/strings.ts") == "src/utils"


def test_single_package_tests_declarations_config_and_scripts_have_no_module(
    tmp_path: Path,
) -> None:
    layout = _build(tmp_path, plain_tree(tmp_path, _SINGLE))

    for path in (
        "src/__tests__/strings.test.ts",
        "src/types/globals.d.ts",
        "test/e2e.spec.ts",
        "jest.config.ts",
        "scripts/release.js",
    ):
        assert layout.module_of(path) is None, path


def test_a_single_package_without_src_has_no_modules_instead_of_one_root(tmp_path: Path) -> None:
    files = plain_tree(tmp_path, {"package.json": "{}", "index.ts": "", "lib/a.ts": ""})

    layout = _build(tmp_path, files)

    assert layout.modules == ()
    assert layout.module_of("lib/a.ts") is None


def test_nested_workspace_packages_stay_inside_the_outermost_one(tmp_path: Path) -> None:
    files = plain_tree(
        tmp_path,
        {
            "package.json": json.dumps({"workspaces": ["packages/**"]}),
            "packages/a/package.json": "{}",
            "packages/a/src/x.ts": "",
            "packages/a/inner/package.json": "{}",
            "packages/a/inner/src/y.ts": "",
        },
    )

    layout = _build(tmp_path, files)

    assert _roots(layout) == {"packages/a": "packages/a"}
    assert layout.module_of("packages/a/inner/src/y.ts") == "packages/a"


def test_a_pnpm_workspace_is_read(tmp_path: Path) -> None:
    files = plain_tree(
        tmp_path,
        {
            "package.json": "{}",
            "pnpm-workspace.yaml": "packages:\n  - 'apps/*'\n",
            "apps/web/package.json": "{}",
            "apps/web/src/main.ts": "",
        },
    )

    assert _roots(_build(tmp_path, files)) == {"apps/web": "apps/web"}


def test_an_invalid_manifest_is_a_permanent_error(tmp_path: Path) -> None:
    files = plain_tree(tmp_path, {"package.json": "{not json"})

    with pytest.raises(PermanentError, match=r"package\.json"):
        _build(tmp_path, files)


def test_vendored_code_inside_src_has_no_module(tmp_path: Path) -> None:
    files = plain_tree(tmp_path, {"package.json": "{}", "src/vendor/lib.ts": "", "src/a/x.ts": ""})

    layout = _build(tmp_path, files)

    assert _roots(layout) == {"src/a": "src/a"}
    assert layout.module_of("src/vendor/lib.ts") is None


@needs_git
def test_a_real_git_monorepo_gives_the_same_layout(tmp_path: Path) -> None:
    files = git_tree(tmp_path / "repo", _MONOREPO)

    layout = _build(tmp_path / "repo", files)

    assert _roots(layout) == {"packages/core": "packages/core", "packages/ui": "packages/ui"}


_ANGULAR: dict[str, str] = {
    "package.json": "{}",
    "angular.json": "{}",
    "projects/ui/src/lib/button.ts": "",
    "projects/ui/src/lib/button.spec.ts": "",
    "projects/ui/src/lib/samples/demo.ts": "",
    "projects/sync/src/index.ts": "",
    "projects/app/src/main.ts": "",
    "projects/docs-only/readme.md": "",
    "scripts/build.ts": "",
}


def test_an_angular_repository_without_src_uses_the_folders_under_projects(
    tmp_path: Path,
) -> None:
    layout = _build(tmp_path, plain_tree(tmp_path, _ANGULAR))

    assert _roots(layout) == {
        "projects/app": "projects/app",
        "projects/sync": "projects/sync",
        "projects/ui": "projects/ui",
    }
    assert {module.rule for module in layout.modules} == {ModuleRule.TS_PROJECTS_DIRECTORY}
    assert layout.module_of("projects/ui/src/lib/button.ts") == "projects/ui"
    for path in (
        "projects/ui/src/lib/button.spec.ts",
        "projects/ui/src/lib/samples/demo.ts",
        "projects/docs-only/readme.md",
        "scripts/build.ts",
    ):
        assert layout.module_of(path) is None, path


def test_src_wins_over_projects_when_both_exist(tmp_path: Path) -> None:
    files = plain_tree(tmp_path, {**_SINGLE, "projects/x/src/a.ts": ""})

    layout = _build(tmp_path, files)

    assert {module.rule for module in layout.modules} <= {
        ModuleRule.TS_SRC_CORE,
        ModuleRule.TS_SRC_DIRECTORY,
    }
