import sys
from pathlib import Path

import pytest

from revarq.adapters.runner.subprocess_bytes_runner import SubprocessBytesRunner
from revarq.domain.errors import ConfigurationError, ContractViolation, PermanentError

_PYTHON = sys.executable
_TIMEOUT = 10.0


def _run(code: str, cwd: Path, data: bytes = b"", env: dict[str, str] | None = None) -> bytes:
    return SubprocessBytesRunner().run([_PYTHON, "-c", code], cwd, _TIMEOUT, data, env)


def test_stdin_bytes_reach_the_process_and_stdout_comes_back_as_bytes(tmp_path: Path) -> None:
    code = "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read()[::-1])"

    assert _run(code, tmp_path, b"\x00\xff abc") == b"cba \xff\x00"


def test_large_input_and_output_do_not_deadlock(tmp_path: Path) -> None:
    code = "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())"
    data = b"x" * 2_000_000

    assert _run(code, tmp_path, data) == data


def test_nonzero_exit_raises_permanent_error_with_the_stderr_tail(tmp_path: Path) -> None:
    code = "import sys; print('boom', file=sys.stderr); sys.exit(3)"

    with pytest.raises(PermanentError, match=r"exited with 3: boom"):
        _run(code, tmp_path)


def test_timeout_raises_permanent_error(tmp_path: Path) -> None:
    with pytest.raises(PermanentError, match=r"timed out after 0.5s"):
        SubprocessBytesRunner().run(
            [_PYTHON, "-c", "import time; time.sleep(5)"], tmp_path, 0.5, b""
        )


def test_missing_executable_raises_configuration_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="executable not found: no-such-binary-xyz"):
        SubprocessBytesRunner().run(["no-such-binary-xyz"], tmp_path, _TIMEOUT, b"")


def test_empty_command_is_a_contract_violation(tmp_path: Path) -> None:
    with pytest.raises(ContractViolation):
        SubprocessBytesRunner().run([], tmp_path, _TIMEOUT, b"")


def test_env_is_merged_and_git_location_variables_are_dropped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIT_DIR", "/should/not/leak")
    code = "import os; print(os.environ.get('GIT_DIR'), os.environ['REVARQ_EXTRA'])"

    output = _run(code, tmp_path, env={"REVARQ_EXTRA": "added"})

    assert output.split() == [b"None", b"added"]
