import os
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from revarq.adapters.runner.subprocess_runner import SubprocessRunner
from revarq.adapters.vcs.git.git_cli_checkout import GitCliCheckout
from revarq.domain.errors import PermanentError
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.ports.command_runner import CommandResult
from tests.fakes.fake_command_runner import FakeCommandRunner

_TIMEOUT = 30.0
_REPO = RepoId("acme", "widgets")
_SHA = Sha("a" * 40)
_VERBS = {"clone", "cat-file", "checkout", "clean", "fetch"}
_OK = CommandResult(stdout="", stderr="")
_NON_INTERACTIVE = {
    "GIT_TERMINAL_PROMPT": "0",
    "GCM_INTERACTIVE": "never",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}


def _make_clone(args: Sequence[str], cwd: Path) -> CommandResult:
    (Path(args[-1]) / ".git").mkdir(parents=True)
    return _OK


def _checkout(runner: FakeCommandRunner, work_dir: Path) -> GitCliCheckout:
    return GitCliCheckout(runner, work_dir, "git", _TIMEOUT)


def _work_dir(tmp_path: Path) -> Path:
    return (tmp_path / "work").resolve()


def test_first_checkout_clones_then_checks_out_in_order(tmp_path: Path) -> None:
    work_dir = _work_dir(tmp_path)
    runner = FakeCommandRunner([_make_clone, _OK, _OK, _OK])
    result = _checkout(runner, work_dir).checkout(_REPO, _SHA)
    target = work_dir / "acme__widgets"
    partial = work_dir / "acme__widgets.partial"
    assert result == target
    assert (target / ".git").is_dir()
    assert not partial.exists()
    assert [(call[0], call[1], call[2]) for call in runner.calls] == [
        (
            (
                "git",
                "clone",
                "--filter=blob:none",
                "--no-checkout",
                "https://github.com/acme/widgets.git",
                str(partial),
            ),
            work_dir,
            _TIMEOUT,
        ),
        (
            (
                "git",
                "--no-lazy-fetch",
                "-C",
                str(target),
                "cat-file",
                "-e",
                f"{_SHA}^{{commit}}",
            ),
            target,
            _TIMEOUT,
        ),
        (
            ("git", "-C", str(target), "checkout", "--force", "--detach", str(_SHA)),
            target,
            _TIMEOUT,
        ),
        (("git", "-C", str(target), "clean", "-ffdx"), target, _TIMEOUT),
    ]
    runner.assert_exhausted()


def test_every_git_call_runs_non_interactively(tmp_path: Path) -> None:
    runner = FakeCommandRunner([_make_clone, _OK, _OK, _OK])
    _checkout(runner, _work_dir(tmp_path)).checkout(_REPO, _SHA)
    assert [call[3] for call in runner.calls] == [_NON_INTERACTIVE] * 4


def test_second_checkout_does_not_clone_again(tmp_path: Path) -> None:
    runner = FakeCommandRunner([_make_clone, _OK, _OK, _OK, _OK, _OK, _OK])
    checkout = _checkout(runner, _work_dir(tmp_path))
    checkout.checkout(_REPO, _SHA)
    checkout.checkout(_REPO, _SHA)
    assert [_verb(call[0]) for call in runner.calls] == [
        "clone",
        "cat-file",
        "checkout",
        "clean",
        "cat-file",
        "checkout",
        "clean",
    ]
    runner.assert_exhausted()


def test_fetches_only_when_the_commit_is_missing_locally(tmp_path: Path) -> None:
    work_dir = _work_dir(tmp_path)
    target = work_dir / "acme__widgets"
    (target / ".git").mkdir(parents=True)
    runner = FakeCommandRunner([PermanentError("git exited with 128"), _OK, _OK, _OK])
    _checkout(runner, work_dir).checkout(_REPO, _SHA)
    assert [call[0] for call in runner.calls] == [
        ("git", "--no-lazy-fetch", "-C", str(target), "cat-file", "-e", f"{_SHA}^{{commit}}"),
        ("git", "-C", str(target), "fetch", "origin", str(_SHA)),
        ("git", "-C", str(target), "checkout", "--force", "--detach", str(_SHA)),
        ("git", "-C", str(target), "clean", "-ffdx"),
    ]
    runner.assert_exhausted()


def test_half_done_clone_directory_is_removed_before_cloning(tmp_path: Path) -> None:
    work_dir = _work_dir(tmp_path)
    target = work_dir / "acme__widgets"
    target.mkdir(parents=True)
    (target / "leftover.txt").write_text("partial", encoding="utf-8")
    seen: list[bool] = []

    def clone(args: Sequence[str], cwd: Path) -> CommandResult:
        seen.append(target.exists())
        return _make_clone(args, cwd)

    runner = FakeCommandRunner([clone, _OK, _OK, _OK])
    _checkout(runner, work_dir).checkout(_REPO, _SHA)
    assert seen == [False]
    assert not (target / "leftover.txt").exists()


def test_leftover_partial_directory_is_discarded_before_cloning(tmp_path: Path) -> None:
    work_dir = _work_dir(tmp_path)
    partial = work_dir / "acme__widgets.partial"
    (partial / ".git").mkdir(parents=True)
    (partial / "stale.txt").write_text("stale", encoding="utf-8")
    stale_seen: list[bool] = []

    def clone(args: Sequence[str], cwd: Path) -> CommandResult:
        stale_seen.append((partial / "stale.txt").exists())
        return _make_clone(args, cwd)

    runner = FakeCommandRunner([clone, _OK, _OK, _OK])
    _checkout(runner, work_dir).checkout(_REPO, _SHA)
    assert stale_seen == [False]
    assert not (work_dir / "acme__widgets" / "stale.txt").exists()


def test_target_appears_only_after_the_clone_succeeds(tmp_path: Path) -> None:
    work_dir = _work_dir(tmp_path)
    target = work_dir / "acme__widgets"
    during_clone: list[bool] = []

    def clone(args: Sequence[str], cwd: Path) -> CommandResult:
        during_clone.append(target.exists())
        return _make_clone(args, cwd)

    runner = FakeCommandRunner([clone, _OK, _OK, _OK])
    _checkout(runner, work_dir).checkout(_REPO, _SHA)
    assert during_clone == [False]
    assert target.exists()


def test_failed_clone_leaves_no_target_directory(tmp_path: Path) -> None:
    work_dir = _work_dir(tmp_path)

    def failing_clone(args: Sequence[str], cwd: Path) -> CommandResult:
        (Path(args[-1]) / ".git").mkdir(parents=True)
        raise PermanentError("git exited with 128: interrupted")

    runner = FakeCommandRunner([failing_clone])
    with pytest.raises(PermanentError, match="interrupted"):
        _checkout(runner, work_dir).checkout(_REPO, _SHA)
    assert not (work_dir / "acme__widgets").exists()


def test_work_dir_is_resolved_on_construction(tmp_path: Path) -> None:
    (tmp_path / "other").mkdir()
    indirect = tmp_path / "other" / ".." / "work"
    runner = FakeCommandRunner([_make_clone, _OK, _OK, _OK])
    result = GitCliCheckout(runner, indirect, "git", _TIMEOUT).checkout(_REPO, _SHA)
    assert result == _work_dir(tmp_path) / "acme__widgets"
    assert runner.calls[0][1] == _work_dir(tmp_path)


def test_clone_failure_propagates(tmp_path: Path) -> None:
    runner = FakeCommandRunner([PermanentError("git exited with 128: not found")])
    with pytest.raises(PermanentError, match="not found"):
        _checkout(runner, tmp_path / "work").checkout(_REPO, _SHA)


def test_custom_clone_url_is_used(tmp_path: Path) -> None:
    runner = FakeCommandRunner([_make_clone, _OK, _OK, _OK])
    checkout = GitCliCheckout(runner, tmp_path / "work", "git", _TIMEOUT, lambda _: "file:///x")
    checkout.checkout(_REPO, _SHA)
    assert runner.calls[0][0][4] == "file:///x"


def test_refuses_to_delete_outside_work_dir(tmp_path: Path) -> None:
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (work_dir / "acme__widgets").symlink_to(outside, target_is_directory=True)
    runner = FakeCommandRunner([])
    with pytest.raises(PermanentError, match="outside the work directory"):
        _checkout(runner, work_dir).checkout(_REPO, _SHA)
    assert outside.exists()


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_checkout_and_tracked_files_against_a_local_repository(tmp_path: Path) -> None:
    origin = tmp_path / "origin"
    origin.mkdir()
    sha = _create_origin_commit(origin)
    work_dir = tmp_path / "work"
    checkout = GitCliCheckout(SubprocessRunner(), work_dir, "git", 60.0, lambda _: origin.as_uri())

    path = checkout.checkout(_REPO, Sha(sha))
    (path / "stray.txt").write_text("untracked", encoding="utf-8")
    again = checkout.checkout(_REPO, Sha(sha))

    assert again == path
    assert checkout.tracked_files(path) == ("README.md", "src/app.py")
    assert not (path / "stray.txt").exists()
    assert _git(path, "config", "remote.origin.partialclonefilter") == "blob:none"

    (origin / "src" / "new.py").write_text("y = 2\n", encoding="utf-8")
    _git(origin, "add", ".")
    _git(origin, "commit", "-q", "-m", "second")
    newer = _git(origin, "rev-parse", "HEAD")
    assert checkout.checkout(_REPO, Sha(newer)) == path
    assert checkout.tracked_files(path) == ("README.md", "src/app.py", "src/new.py")


def _verb(args: Sequence[str]) -> str:
    return next(arg for arg in args if arg in _VERBS)


def _git(cwd: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
        env=_isolated_env(),
    )
    return completed.stdout.strip()


def _create_origin_commit(origin: Path) -> str:
    _git(origin, "init", "-q")
    _git(origin, "config", "uploadpack.allowfilter", "true")
    _git(origin, "config", "uploadpack.allowAnySHA1InWant", "true")
    (origin / "src").mkdir()
    (origin / "README.md").write_text("hi", encoding="utf-8")
    (origin / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
    _git(origin, "add", ".")
    _git(origin, "commit", "-q", "-m", "init")
    return _git(origin, "rev-parse", "HEAD")


def _isolated_env() -> dict[str, str]:
    """Ambiente sem ``GIT_*``: o teste nunca pode tocar o repositório do projeto."""
    return {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
