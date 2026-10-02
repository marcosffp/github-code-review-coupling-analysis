import json
from pathlib import Path

import pytest

from revarq.adapters.modules.ts_workspace_layout import TsWorkspaceLayout
from revarq.domain.errors import ContractViolation, PermanentError


def _write(root: Path, relative: str, content: str) -> str:
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return relative


def _workspace(root: Path, patterns: list[str], *directories: str) -> list[str]:
    files = [_write(root, "package.json", json.dumps({"workspaces": patterns}))]
    files.extend(_write(root, f"{directory}/package.json", "{}") for directory in directories)
    return files


def test_workspace_with_three_packages(tmp_path: Path) -> None:
    files = _workspace(tmp_path, ["packages/*"], "packages/a", "packages/b", "packages/c")

    layout = TsWorkspaceLayout().detect(tmp_path, tuple(files))

    assert dict(layout.roots) == {
        "packages/a": "packages/a",
        "packages/b": "packages/b",
        "packages/c": "packages/c",
    }


def test_without_workspace_a_single_root_module(tmp_path: Path) -> None:
    files = [_write(tmp_path, "package.json", "{}"), "src/index.ts"]

    layout = TsWorkspaceLayout().detect(tmp_path, tuple(files))

    assert dict(layout.roots) == {".": "<root>"}
    assert layout.module_of("src/index.ts") == "<root>"


def test_empty_repository_is_a_single_root_module(tmp_path: Path) -> None:
    layout = TsWorkspaceLayout().detect(tmp_path, ())

    assert dict(layout.roots) == {".": "<root>"}


def test_nested_packages_resolve_to_the_most_specific(tmp_path: Path) -> None:
    files = _workspace(tmp_path, ["packages/**"], "packages/a", "packages/a/inner")

    layout = TsWorkspaceLayout().detect(tmp_path, tuple(files))

    assert dict(layout.roots) == {
        "packages/a": "packages/a",
        "packages/a/inner": "packages/a/inner",
    }
    assert layout.module_of("packages/a/inner/src/x.ts") == "packages/a/inner"
    assert layout.module_of("packages/a/src/x.ts") == "packages/a"
    assert layout.module_of("tools/y.ts") is None


def test_invalid_path_in_the_repository_is_a_permanent_error(tmp_path: Path) -> None:
    files = _workspace(tmp_path, ["**"], "a\\b")

    with pytest.raises(PermanentError, match="module layout") as raised:
        TsWorkspaceLayout().detect(tmp_path, tuple(files))

    assert isinstance(raised.value.__cause__, ContractViolation)


def test_invalid_workspace_file_propagates(tmp_path: Path) -> None:
    files = [_write(tmp_path, "package.json", "{oops")]

    with pytest.raises(PermanentError, match=r"package\.json"):
        TsWorkspaceLayout().detect(tmp_path, tuple(files))
