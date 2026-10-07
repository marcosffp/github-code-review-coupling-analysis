import os
from pathlib import Path

import pytest

from revarq.adapters.vcs.git.git_cli_checkout import GitCliCheckout
from revarq.domain.errors import PermanentError
from revarq.ports.command_runner import CommandResult
from tests.fakes.fake_command_runner import FakeCommandRunner

_TIMEOUT = 30.0
_NON_INTERACTIVE = {
    "GIT_TERMINAL_PROMPT": "0",
    "GCM_INTERACTIVE": "never",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}


def _checkout(runner: FakeCommandRunner, tmp_path: Path) -> GitCliCheckout:
    return GitCliCheckout(runner, tmp_path / "work", "git", _TIMEOUT)


def _listing(*paths: str) -> CommandResult:
    return CommandResult(stdout="".join(f"{path}\0" for path in paths), stderr="")


def test_runs_the_exact_ls_files_command(tmp_path: Path) -> None:
    runner = FakeCommandRunner([_listing("a.py")])
    repo_dir = tmp_path / "repo"
    _checkout(runner, tmp_path).tracked_files(repo_dir)
    assert runner.calls == [
        (("git", "-C", str(repo_dir), "ls-files", "-z"), repo_dir, _TIMEOUT, _NON_INTERACTIVE)
    ]
    runner.assert_exhausted()


def test_git_runs_non_interactively(tmp_path: Path) -> None:
    runner = FakeCommandRunner([_listing("a.py")])
    _checkout(runner, tmp_path).tracked_files(tmp_path)
    assert runner.calls[0][3] == _NON_INTERACTIVE


def test_splits_on_nul_without_empties_and_sorts(tmp_path: Path) -> None:
    runner = FakeCommandRunner([_listing("b/z.py", "a.py", "b/a.py")])
    files = _checkout(runner, tmp_path).tracked_files(tmp_path)
    assert files == ("a.py", "b/a.py", "b/z.py")


def test_empty_listing_gives_no_files(tmp_path: Path) -> None:
    runner = FakeCommandRunner([CommandResult(stdout="", stderr="")])
    assert _checkout(runner, tmp_path).tracked_files(tmp_path) == ()


def test_path_with_spaces_is_preserved(tmp_path: Path) -> None:
    runner = FakeCommandRunner([_listing("my dir/my file.py")])
    assert _checkout(runner, tmp_path).tracked_files(tmp_path) == ("my dir/my file.py",)


def test_non_canonical_path_raises_permanent_error(tmp_path: Path) -> None:
    runner = FakeCommandRunner([_listing("ok.py", "a/../b.py")])
    with pytest.raises(PermanentError, match=r"a/\.\./b\.py"):
        _checkout(runner, tmp_path).tracked_files(tmp_path)
