from pathlib import Path

from revarq.adapters.system.system_environment_probe import SystemEnvironmentProbe
from revarq.domain.errors import ConfigurationError, PermanentError
from revarq.domain.models.run_metadata import UNKNOWN
from revarq.ports.command_runner import CommandResult
from tests.fakes.fake_command_runner import FakeCommandRunner

_SHA = "0123456789abcdef0123456789abcdef01234567"


def _probe(runner: FakeCommandRunner, tmp_path: Path) -> SystemEnvironmentProbe:
    return SystemEnvironmentProbe(
        runner,
        code_root=tmp_path,
        git_executable="git",
        node_executable="node",
        dependency_cruiser_version="16.3.0",
        typescript_version="5.5.4",
    )


def _ok(text: str) -> CommandResult:
    return CommandResult(stdout=text, stderr="")


def test_collects_the_commit_hash_and_the_tool_versions(tmp_path: Path) -> None:
    runner = FakeCommandRunner([_ok(f"{_SHA}\n"), _ok("v20.11.1\n")])

    environment = _probe(runner, tmp_path).probe()

    assert environment.code_hash == _SHA
    assert environment.tools["node"] == "v20.11.1"
    assert environment.tools["dependency_cruiser"] == "16.3.0"
    assert environment.tools["typescript"] == "5.5.4"
    assert set(environment.tools) == {
        "python",
        "node",
        "grimp",
        "dependency_cruiser",
        "typescript",
    }
    assert environment.tools["python"].count(".") == 2
    assert environment.tools["grimp"] != ""
    git_call, node_call = runner.calls
    assert git_call[0] == ("git", "rev-parse", "HEAD")
    assert git_call[1] == tmp_path
    assert node_call[0] == ("node", "--version")


def test_outside_a_git_repository_the_hash_is_unknown(tmp_path: Path) -> None:
    runner = FakeCommandRunner(
        [PermanentError("git exited with 128: not a git repository"), _ok("v1")]
    )

    assert _probe(runner, tmp_path).probe().code_hash == UNKNOWN


def test_a_missing_git_or_node_is_unknown_not_an_error(tmp_path: Path) -> None:
    runner = FakeCommandRunner([ConfigurationError("no git"), ConfigurationError("no node")])

    environment = _probe(runner, tmp_path).probe()

    assert environment.code_hash == UNKNOWN
    assert environment.tools["node"] == UNKNOWN


def test_an_output_that_is_not_a_commit_hash_is_unknown(tmp_path: Path) -> None:
    runner = FakeCommandRunner([_ok("garbage\n"), _ok("v1\n")])

    assert _probe(runner, tmp_path).probe().code_hash == UNKNOWN


def test_the_toolchain_versions_are_none_when_the_command_is_missing(tmp_path: Path) -> None:
    runner = FakeCommandRunner(
        [
            _ok("v22.13.0\n"),
            _ok("git version 2.45.0\n"),
            ConfigurationError("x"),
            PermanentError("y"),
        ]
    )
    probe = _probe(runner, tmp_path)

    assert probe.node_version() == "v22.13.0"
    assert probe.git_version() == "git version 2.45.0"
    assert probe.node_version() is None
    assert probe.git_version() is None
