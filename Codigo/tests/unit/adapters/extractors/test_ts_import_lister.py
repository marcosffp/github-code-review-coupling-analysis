import json
import shutil
from pathlib import Path

import pytest

from revarq.adapters.extractors.npx_prefix import npx_prefix
from revarq.adapters.extractors.ts_import_lister import (
    DEFAULT_SCRIPT,
    NodeTsImportLister,
    npx_node_command,
    parse_tool_output,
)
from revarq.adapters.runner.subprocess_runner import SubprocessRunner
from revarq.domain.errors import PermanentError
from revarq.ports.command_runner import CommandResult
from tests.fakes.fake_command_runner import FakeCommandRunner
from tests.fakes.node_typescript import SKIP_REASON, node_lister

_TIMEOUT = 60.0
_SOURCE = """
import a from './a';
import type { T } from './types';
import { type U, V } from "./uv";
import './side';
export * from './reexp';
export { x } from './x2';
export type { Y } from './y';
import z = require('./legacy');
const r = require('./req');
const d = await import('./dyn');
const t = import(`./tpl`);
const unknown = import(name);
// import fake from './comment'
const s = "import './instr'";
import './a';
"""
_EXPECTED = (
    "./a",
    "./types",
    "./uv",
    "./side",
    "./reexp",
    "./x2",
    "./y",
    "./legacy",
    "./req",
    "./dyn",
    "./tpl",
)


def test_the_tool_script_is_versioned_in_the_repository() -> None:
    assert DEFAULT_SCRIPT.is_file()
    assert DEFAULT_SCRIPT.parts[-3:] == ("tools", "ts_imports", "ts_imports.js")


def test_the_command_pins_typescript_through_npx() -> None:
    assert npx_node_command("npx", "5.9.3") == [
        "npx",
        "--yes",
        "--prefix",
        npx_prefix(),
        "-p",
        "typescript@5.9.3",
        "--",
        "node",
    ]


# --- lado Python, com saída pronta -----------------------------------------


def test_parse_tool_output_returns_the_version_and_the_imports() -> None:
    stdout = json.dumps({"typescript_version": "5.9.3", "imports": {"k1": ["./a", "b"], "k2": []}})

    assert parse_tool_output(stdout, {"k1", "k2"}) == (
        "5.9.3",
        {"k1": ("./a", "b"), "k2": ()},
    )


@pytest.mark.parametrize(
    "stdout",
    [
        "not json",
        "[]",
        json.dumps({"imports": {}}),
        json.dumps({"typescript_version": "5", "imports": []}),
        json.dumps({"typescript_version": "5", "imports": {"k": "./a"}}),
        json.dumps({"typescript_version": "5", "imports": {"k": [1]}}),
        json.dumps({"typescript_version": "5", "imports": {}}),
    ],
)
def test_parse_tool_output_rejects_invalid_documents(stdout: str) -> None:
    with pytest.raises(PermanentError, match="invalid ts_imports output"):
        parse_tool_output(stdout, {"k"})


def test_the_lister_writes_the_input_and_parses_the_output(tmp_path: Path) -> None:
    seen: dict[str, object] = {}

    def fake(args: object, cwd: Path) -> CommandResult:
        assert isinstance(args, list)
        seen["args"] = list(args)
        seen["cwd"] = cwd
        seen["input"] = json.loads(Path(args[-1]).read_text(encoding="utf-8"))
        return CommandResult(
            json.dumps({"typescript_version": "5.9.3", "imports": {"k": ["./a"]}}), ""
        )

    runner = FakeCommandRunner([fake])
    lister = NodeTsImportLister(runner, ["node"], 7.0, script=tmp_path / "tool.js", env={"A": "1"})

    result = lister.list_imports({"k": "import './a'"})

    assert result == {"k": ("./a",)}
    assert lister.typescript_version == "5.9.3"
    assert seen["input"] == {"files": [{"id": "k", "text": "import './a'"}]}
    assert seen["args"][:2] == ["node", str(tmp_path / "tool.js")]  # type: ignore[index]
    assert runner.calls[0][2:] == (7.0, {"A": "1"})
    assert not Path(str(seen["cwd"])).exists()  # a pasta temporária foi removida


def test_the_lister_does_not_run_the_tool_for_no_files() -> None:
    runner = FakeCommandRunner([])

    assert NodeTsImportLister(runner, ["node"], 1.0).list_imports({}) == {}
    assert runner.calls == []


# --- ferramenta real -------------------------------------------------------


def test_the_real_tool_lists_every_import_form(tmp_path: Path) -> None:
    lister = node_lister(tmp_path)
    if lister is None:
        pytest.skip(SKIP_REASON)

    result = lister.list_imports({"b": "import './b'", "a": _SOURCE})

    assert result["a"] == _EXPECTED
    assert result["b"] == ("./b",)
    assert lister.typescript_version is not None


def test_the_real_tool_output_is_deterministic(tmp_path: Path) -> None:
    lister = node_lister(tmp_path)
    if lister is None:
        pytest.skip(SKIP_REASON)
    texts = {"z": "import 'z'", "a": "import 'a'", "m": "import 'm'"}

    first = lister.list_imports(texts)
    second = lister.list_imports(dict(reversed(list(texts.items()))))

    assert first == second
    assert list(first) == sorted(first)


def test_the_real_tool_fails_loudly_without_typescript(tmp_path: Path) -> None:
    if shutil.which("node") is None:
        pytest.skip("node is not installed")
    lister = NodeTsImportLister(
        SubprocessRunner(), ["node"], _TIMEOUT, env={"NODE_PATH": str(tmp_path)}
    )

    with pytest.raises(PermanentError, match="typescript"):
        lister.list_imports({"a": "import 'a'"})
