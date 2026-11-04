import importlib.metadata
import json
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from revarq.adapters.extractors.grimp_extractor import GrimpExtractor
from revarq.domain.errors import PermanentError
from revarq.domain.models.file_edge import FileEdge
from revarq.ports.command_runner import CommandResult
from tests.fakes.fake_command_runner import FakeCommandRunner

_ROOT = Path("/work/repo")
_INSTALLED_TOOL = f"grimp {importlib.metadata.version('grimp')}"


def _result(edges: list[list[str]], version: str = "9.9", skipped: int = 0) -> CommandResult:
    document = {"edges": edges, "grimp_version": version, "skipped": skipped}
    return CommandResult(json.dumps(document), "")


def test_runs_the_isolated_worker_with_the_root_packages() -> None:
    runner = FakeCommandRunner([_result([])])
    extractor = GrimpExtractor(runner, "python3", timeout_seconds=300.0)

    extractor.extract(_ROOT, ("pkg/__init__.py", "src/lib/__init__.py", "README.md"))

    args, cwd, timeout, env = runner.calls[0]
    assert args == (
        "python3",
        "-P",
        "-m",
        "revarq.adapters.extractors.grimp_worker",
        str(_ROOT),
        "lib=src/lib",
        "pkg=pkg",
    )
    assert (timeout, env) == (300.0, None)
    assert not cwd.is_relative_to(_ROOT)
    assert not cwd.exists()


def test_parses_the_worker_output_and_uses_its_grimp_version() -> None:
    runner = FakeCommandRunner([_result([["pkg/b.py", "pkg/a.py"], ["pkg/a.py", "pkg/c.py"]])])

    extraction = GrimpExtractor(runner, timeout_seconds=1.0).extract(_ROOT, ("pkg/__init__.py",))

    assert extraction.tool == "grimp 9.9"
    assert extraction.edges == (FileEdge("pkg/a.py", "pkg/c.py"), FileEdge("pkg/b.py", "pkg/a.py"))


def test_skipped_files_are_reported_as_unresolved() -> None:
    runner = FakeCommandRunner([_result([], skipped=3)])

    extraction = GrimpExtractor(runner, timeout_seconds=1.0).extract(_ROOT, ("pkg/__init__.py",))

    assert extraction.unresolved == 3


def test_without_root_packages_the_runner_is_not_called() -> None:
    runner = FakeCommandRunner([])

    extraction = GrimpExtractor(runner, timeout_seconds=1.0).extract(_ROOT, ("setup.py",))

    assert extraction.tool == _INSTALLED_TOOL
    assert extraction.edges == ()
    assert runner.calls == []


@pytest.mark.parametrize(
    "stdout",
    [
        "not json",
        "[]",
        '{"edges": 1, "grimp_version": "1"}',
        '{"edges": [["a.py"]], "grimp_version": "1"}',
        '{"edges": [[1, 2]], "grimp_version": "1"}',
        '{"edges": []}',
        '{"edges": [], "grimp_version": ""}',
        '{"edges": [], "grimp_version": "1"}',
        '{"edges": [], "grimp_version": "1", "skipped": -1}',
        '{"edges": [], "grimp_version": "1", "skipped": true}',
        '{"edges": [], "grimp_version": "1", "skipped": "2"}',
    ],
)
def test_invalid_output_is_a_permanent_error(stdout: str) -> None:
    runner = FakeCommandRunner([CommandResult(stdout, "")])

    with pytest.raises(PermanentError):
        GrimpExtractor(runner, timeout_seconds=1.0).extract(_ROOT, ("pkg/__init__.py",))


class _LocalRunner:
    """Executor mínimo de teste (a B1 ainda não está na base)."""

    def run(
        self,
        args: Sequence[str],
        cwd: Path,
        timeout_seconds: float,
        env: Mapping[str, str] | None = None,
    ) -> CommandResult:
        completed = subprocess.run(
            list(args),
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
        if completed.returncode != 0:
            raise PermanentError(completed.stderr)
        return CommandResult(completed.stdout, completed.stderr)


def _write_repo(root: Path, files: dict[str, str]) -> None:
    for relative, content in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def _extractor() -> GrimpExtractor:
    return GrimpExtractor(_LocalRunner(), sys.executable, timeout_seconds=60.0)


_MINIMAL = {
    "pkg/__init__.py": "",
    "pkg/a.py": "import json\nfrom pkg import b\n",
    "pkg/b.py": "",
    "pkg/sub/__init__.py": "from pkg import a\n",
}


def test_real_worker_process_on_a_minimal_package(tmp_path: Path) -> None:
    _write_repo(tmp_path, _MINIMAL)

    extraction = _extractor().extract(tmp_path, tuple(_MINIMAL))

    assert extraction.tool == _INSTALLED_TOOL
    assert extraction.edges == (
        FileEdge("pkg/a.py", "pkg/b.py"),
        FileEdge("pkg/sub/__init__.py", "pkg/a.py"),
    )


def test_repository_code_is_never_executed_by_the_worker(tmp_path: Path) -> None:
    hijack = "raise SystemExit('repository code was executed')\n"
    loose = ("json.py", "grimp.py", "textwrap.py", "ast.py", "sitecustomize.py")
    files = {**_MINIMAL, **dict.fromkeys(loose, hijack)}
    _write_repo(tmp_path, files)

    extraction = _extractor().extract(tmp_path, tuple(files))

    assert extraction.edges == (
        FileEdge("pkg/a.py", "pkg/b.py"),
        FileEdge("pkg/sub/__init__.py", "pkg/a.py"),
    )


def test_package_under_src_is_found_through_the_symlink(tmp_path: Path) -> None:
    files = {
        "src/lib/__init__.py": "",
        "src/lib/a.py": "from lib import b\n",
        "src/lib/b.py": "",
        "src/ast.py": "raise SystemExit('loose repo module')\n",
    }
    _write_repo(tmp_path, files)

    extraction = _extractor().extract(tmp_path, tuple(files))

    assert extraction.edges == (FileEdge("src/lib/a.py", "src/lib/b.py"),)


def test_a_file_with_a_syntax_error_is_reported_as_unparsed_and_the_rest_is_extracted(
    tmp_path: Path,
) -> None:
    files = {
        "pkg/__init__.py": "",
        "pkg/a.py": "from pkg import b\n",
        "pkg/b.py": "",
        "pkg/bad.py": "def (:\n",
    }
    _write_repo(tmp_path, files)

    extraction = _extractor().extract(tmp_path, tuple(files))

    assert extraction.unparsed == ("pkg/bad.py",)
    assert extraction.scanned == 4
    assert [(e.source, e.target) for e in extraction.edges] == [("pkg/a.py", "pkg/b.py")]
