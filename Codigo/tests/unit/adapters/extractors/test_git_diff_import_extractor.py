import json
from collections.abc import Callable
from pathlib import Path

import pytest

from revarq.adapters.extractors.git_diff_import_extractor import GitDiffImportExtractor
from revarq.adapters.extractors.git_object_reader import GitObjectReader
from revarq.adapters.extractors.ts_import_lister import ImportLister
from revarq.adapters.runner.subprocess_bytes_runner import SubprocessBytesRunner
from revarq.adapters.runner.subprocess_runner import SubprocessRunner
from revarq.domain.models.import_edges import OutEdges, Unresolved, UnresolvedKind
from tests.fakes.full_extraction import full_out_edges
from tests.fakes.git_repository import (
    commit_files,
    git,
    init_repository,
    make_partial_clone,
    needs_git,
)
from tests.fakes.node_typescript import SKIP_REASON, node_lister
from tests.fakes.regex_import_lister import RegexImportLister

pytestmark = needs_git

_TIMEOUT = 60.0


def _extractor(lister: ImportLister, *, max_blob_bytes: int = 1_000_000) -> GitDiffImportExtractor:
    reader = GitObjectReader(SubprocessRunner(), SubprocessBytesRunner(), "git", _TIMEOUT)
    return GitDiffImportExtractor(reader, lister, max_blob_bytes=max_blob_bytes)


@pytest.fixture(params=["regex", "node"])
def lister(request: pytest.FixtureRequest, tmp_path: Path) -> ImportLister:
    if request.param == "regex":
        return RegexImportLister()
    real = node_lister(tmp_path)
    if real is None:
        pytest.skip(SKIP_REASON)
    return real


# --- Python -----------------------------------------------------------------

_PY_C1 = {
    "pkg/__init__.py": "",
    "pkg/a.py": "import pkg.b\nfrom pkg import util\n",
    "pkg/b.py": "",
    "pkg/util.py": "",
    "pkg/old.py": "import pkg.a\n",
    "pkg/sub/__init__.py": "from . import d\n",
    "pkg/sub/c.py": "from .d import x\nfrom .. import b\n",
    "pkg/sub/d.py": "",
    "scripts/tool.py": "import pkg.a\n",
    "README.md": "# not code\n",
}
_PY_C2 = {
    "pkg/a.py": "import pkg.b2\n\n\ndef f():\n    from pkg.sub import c\n",
    "pkg/b.py": None,
    "pkg/b2.py": "",
    "pkg/new.py": "from pkg import a\nimport os\n",
    "pkg/old.py": None,
}


def _python_repo(tmp_path: Path) -> tuple[Path, str, str]:
    repo = init_repository(tmp_path / "py")
    first = commit_files(repo, _PY_C1)
    second = commit_files(repo, _PY_C2)
    return repo, first, second


def test_python_edges_at_the_parent_commit(tmp_path: Path) -> None:
    repo, first, _ = _python_repo(tmp_path)

    result = _extractor(RegexImportLister()).extract(
        repo,
        first,
        ["pkg/a.py", "pkg/sub/__init__.py", "pkg/sub/c.py", "scripts/tool.py", "README.md"],
    )

    assert result == {
        "pkg/a.py": OutEdges("pkg/a.py", ("pkg/b.py", "pkg/util.py"), ()),
        "pkg/sub/__init__.py": OutEdges("pkg/sub/__init__.py", ("pkg/sub/d.py",), ()),
        "pkg/sub/c.py": OutEdges("pkg/sub/c.py", ("pkg/b.py", "pkg/sub/d.py"), ()),
        "scripts/tool.py": OutEdges("scripts/tool.py", (), ()),
    }


def test_python_edges_at_the_merge_commit_cover_added_removed_and_renamed_files(
    tmp_path: Path,
) -> None:
    repo, _, second = _python_repo(tmp_path)
    changed = ["pkg/a.py", "pkg/b.py", "pkg/b2.py", "pkg/new.py", "pkg/old.py"]

    result = _extractor(RegexImportLister()).extract(repo, second, changed)

    assert sorted(result) == ["pkg/a.py", "pkg/b2.py", "pkg/new.py"]  # removidos ficam de fora
    assert result["pkg/a.py"].targets == ("pkg/b2.py", "pkg/sub/c.py")
    assert result["pkg/new.py"].targets == ("pkg/a.py",)
    assert result["pkg/b2.py"].targets == ()


def test_extract_many_reads_parent_and_merge_in_one_call(tmp_path: Path) -> None:
    repo, first, second = _python_repo(tmp_path)

    result = _extractor(RegexImportLister()).extract_many(
        repo, {first: ["pkg/a.py"], second: ["pkg/a.py", "pkg/old.py"]}
    )

    assert result[first]["pkg/a.py"].targets == ("pkg/b.py", "pkg/util.py")
    assert result[second]["pkg/a.py"].targets == ("pkg/b2.py", "pkg/sub/c.py")
    assert "pkg/old.py" not in result[second]


def test_python_syntax_errors_and_large_blobs_are_reported_per_file(tmp_path: Path) -> None:
    repo = init_repository(tmp_path / "bad")
    sha = commit_files(
        repo,
        {
            "pkg/__init__.py": "",
            "pkg/py2.py": "print 'old'\n",
            "pkg/big.py": "# " + "x" * 200 + "\n",
            "pkg/ok.py": "import pkg.py2\n",
        },
    )

    result = _extractor(RegexImportLister(), max_blob_bytes=100).extract(
        repo, sha, ["pkg/py2.py", "pkg/big.py", "pkg/ok.py"]
    )

    assert result["pkg/py2.py"].error is not None
    assert result["pkg/py2.py"].error.startswith("syntax error")
    assert "larger than 100 bytes" in (result["pkg/big.py"].error or "")
    assert result["pkg/ok.py"].targets == ("pkg/py2.py",)


# --- TypeScript -------------------------------------------------------------

_MAIN_V1 = """\
import { cfg } from '#cfg';
import type { T } from './types';
import lib from './lib';
import { ui } from '@acme/ui';
import { x } from '@app/util';
export { y } from './reexp';
const z = require('./legacy');
const d = import('./lazy');
import fs from 'fs';
import react from 'react';
import missing from './missing';
"""

_TS_C1: dict[str, str | None] = {
    "package.json": json.dumps({"name": "root", "workspaces": ["packages/*"]}),
    "tsconfig.json": json.dumps(
        {"compilerOptions": {"baseUrl": ".", "paths": {"@app/*": ["packages/app/src/*"]}}}
    ),
    "packages/app/package.json": json.dumps(
        {"name": "@acme/app", "imports": {"#cfg": "./src/config.ts"}}
    ),
    "packages/app/src/main.ts": _MAIN_V1,
    "packages/app/src/config.ts": "export const cfg = 1;\n",
    "packages/app/src/types.ts": "export type T = 1;\n",
    "packages/app/src/lib/index.ts": "export default 1;\n",
    "packages/app/src/util.ts": "export const x = 1;\n",
    "packages/app/src/reexp.ts": "export const y = 1;\n",
    "packages/app/src/legacy.js": "module.exports = 1;\n",
    "packages/app/src/lazy.ts": "export {};\n",
    "packages/app/src/other.ts": "import './util';\n",
    "packages/ui/package.json": json.dumps({"name": "@acme/ui", "main": "dist/index.js"}),
    "packages/ui/src/index.ts": "import './button';\n",
    "packages/ui/src/button.tsx": "export {};\n",
}
_TS_C2: dict[str, str | None] = {
    "packages/app/src/main.ts": "import { x } from './helpers';\nimport '@acme/ui/button';\n",
    "packages/app/src/util.ts": None,
    "packages/app/src/helpers.ts": "export const x = 1;\n",
    "packages/app/src/other.ts": "import './helpers';\nimport type { T } from './types';\n",
}


def _typescript_repo(tmp_path: Path) -> tuple[Path, str, str]:
    repo = init_repository(tmp_path / "ts")
    first = commit_files(repo, _TS_C1)
    second = commit_files(repo, _TS_C2)
    return repo, first, second


def test_typescript_edges_cover_every_import_form(tmp_path: Path, lister: ImportLister) -> None:
    repo, first, _ = _typescript_repo(tmp_path)

    result = _extractor(lister).extract(repo, first, ["packages/app/src/main.ts"])

    main = result["packages/app/src/main.ts"]
    assert main.targets == (
        "packages/app/src/config.ts",
        "packages/app/src/lazy.ts",
        "packages/app/src/legacy.js",
        "packages/app/src/lib/index.ts",
        "packages/app/src/reexp.ts",
        "packages/app/src/types.ts",
        "packages/app/src/util.ts",
        "packages/ui/src/index.ts",
    )
    assert main.unresolved == (
        Unresolved(UnresolvedKind.EXTERNAL, "./missing"),
        Unresolved(UnresolvedKind.EXTERNAL, "react"),
    )


def test_typescript_edges_after_a_rename_and_a_removal(
    tmp_path: Path, lister: ImportLister
) -> None:
    repo, _, second = _typescript_repo(tmp_path)
    changed = [
        "packages/app/src/main.ts",
        "packages/app/src/util.ts",
        "packages/app/src/helpers.ts",
        "packages/app/src/other.ts",
    ]

    result = _extractor(lister).extract(repo, second, changed)

    assert "packages/app/src/util.ts" not in result
    assert result["packages/app/src/main.ts"].targets == (
        "packages/app/src/helpers.ts",
        "packages/ui/src/button.tsx",
    )
    assert result["packages/app/src/other.ts"].targets == (
        "packages/app/src/helpers.ts",
        "packages/app/src/types.ts",
    )


def test_typescript_tool_runs_once_per_request_with_each_distinct_blob_once(
    tmp_path: Path,
) -> None:
    repo, first, second = _typescript_repo(tmp_path)
    counting = RegexImportLister()

    _extractor(counting).extract_many(
        repo,
        {
            first: ["packages/app/src/other.ts", "packages/ui/src/index.ts"],
            second: ["packages/app/src/other.ts", "packages/ui/src/index.ts"],
        },
    )

    assert counting.calls == 1


# --- equivalência com a extração completa -----------------------------------


def _changed(repo: Path, old: str, new: str) -> list[str]:
    return git(repo, "diff", "--name-only", old, new).splitlines()


def _restricted(full: dict[str, OutEdges], sources: list[str]) -> dict[str, OutEdges]:
    return {path: full[path] for path in sorted(sources) if path in full}


@pytest.mark.parametrize("language", ["python", "typescript"])
def test_diff_local_edges_equal_the_full_extraction_restricted_to_the_changed_files(
    tmp_path: Path, lister: ImportLister, language: str
) -> None:
    build: Callable[[Path], tuple[Path, str, str]] = (
        _python_repo if language == "python" else _typescript_repo
    )
    repo, parent, merge = build(tmp_path)
    changed = _changed(repo, parent, merge)
    extractor = _extractor(lister)

    local = extractor.extract_many(repo, {parent: changed, merge: changed})

    for commit in (parent, merge):
        full = full_out_edges(repo, commit, lister)
        assert local[commit] == _restricted(full, changed)
    assert any(local[merge].values())


def test_equivalence_holds_on_a_partial_clone_that_only_fetches_what_it_needs(
    tmp_path: Path, lister: ImportLister
) -> None:
    origin, parent, merge = _typescript_repo(tmp_path)
    clone = make_partial_clone(origin, tmp_path / "clone")
    changed = _changed(origin, parent, merge)

    local = _extractor(lister).extract_many(clone, {parent: changed, merge: changed})

    for commit in (parent, merge):
        assert local[commit] == _restricted(full_out_edges(origin, commit, lister), changed)
    missing = git(clone, "rev-list", "--objects", "--missing=print", merge).count("\n?")
    assert missing > 0  # os blobs não lidos continuam fora do clone


def test_equivalence_for_a_mixed_repository(tmp_path: Path, lister: ImportLister) -> None:
    repo = init_repository(tmp_path / "mixed")
    files: dict[str, str | None] = {
        **_PY_C1,
        "web/package.json": json.dumps({"name": "web"}),
        "web/src/a.ts": "import './b';\nimport 'react';\n",
        "web/src/b.ts": "export {};\n",
    }
    parent = commit_files(repo, files)
    merge = commit_files(
        repo,
        {"web/src/a.ts": "import './b';\nimport './c';\n", "web/src/c.ts": "export {};\n"}
        | {"pkg/a.py": "import pkg.util\n"},
    )
    changed = _changed(repo, parent, merge)

    local = _extractor(lister).extract_many(repo, {parent: changed, merge: changed})

    for commit in (parent, merge):
        assert local[commit] == _restricted(full_out_edges(repo, commit, lister), changed)
