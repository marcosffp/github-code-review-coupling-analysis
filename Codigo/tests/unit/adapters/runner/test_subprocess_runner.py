import sys
import time
from pathlib import Path

import pytest

from revarq.adapters.runner.subprocess_runner import SubprocessRunner
from revarq.domain.errors import ConfigurationError, ContractViolation, PermanentError
from revarq.ports.command_runner import CommandResult

_PYTHON = sys.executable
_TIMEOUT = 10.0


def _run_code(code: str, cwd: Path, env: dict[str, str] | None = None) -> CommandResult:
    return SubprocessRunner().run([_PYTHON, "-c", code], cwd, _TIMEOUT, env)


def test_captures_stdout_and_stderr(tmp_path: Path) -> None:
    code = "import sys; print('out'); print('err', file=sys.stderr)"
    result = _run_code(code, tmp_path)
    assert result.stdout.strip() == "out"
    assert result.stderr.strip() == "err"


def test_nonzero_exit_raises_permanent_error_with_stderr(tmp_path: Path) -> None:
    code = "import sys; print('boom', file=sys.stderr); sys.exit(3)"
    with pytest.raises(PermanentError, match=r"exited with 3: boom"):
        _run_code(code, tmp_path)


def test_only_last_twenty_stderr_lines_are_reported(tmp_path: Path) -> None:
    code = "import sys\nfor i in range(30): print(f'line{i}', file=sys.stderr)\nsys.exit(1)"
    with pytest.raises(PermanentError) as info:
        _run_code(code, tmp_path)
    message = str(info.value)
    assert "line9\n" not in message
    assert "line10" in message
    assert "line29" in message


def test_timeout_raises_permanent_error(tmp_path: Path) -> None:
    with pytest.raises(PermanentError, match=r"timed out after 0.5s"):
        SubprocessRunner().run([_PYTHON, "-c", "import time; time.sleep(5)"], tmp_path, 0.5)


def test_missing_executable_raises_configuration_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="executable not found: no-such-binary-xyz"):
        SubprocessRunner().run(["no-such-binary-xyz"], tmp_path, _TIMEOUT)


def test_env_is_merged_over_the_inherited_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("REVARQ_INHERITED", "base")
    code = "import os; print(os.environ['REVARQ_INHERITED'], os.environ['REVARQ_EXTRA'])"
    result = _run_code(code, tmp_path, env={"REVARQ_EXTRA": "added"})
    assert result.stdout.split() == ["base", "added"]


def test_cwd_is_respected(tmp_path: Path) -> None:
    result = _run_code("import os; print(os.getcwd())", tmp_path)
    assert Path(result.stdout.strip()).resolve() == tmp_path.resolve()


def test_stdin_is_closed_so_readers_see_eof(tmp_path: Path) -> None:
    result = SubprocessRunner().run(
        [_PYTHON, "-c", "import sys; print(repr(sys.stdin.read()))"], tmp_path, 5.0
    )
    assert result.stdout.strip() == "''"


def test_timeout_kills_descendant_processes(tmp_path: Path) -> None:
    marker = tmp_path / "late.txt"
    late = f"import time, pathlib; time.sleep(2); pathlib.Path({str(marker)!r}).write_text('x')"
    parent = (
        "import subprocess, sys, time; "
        f"subprocess.Popen([sys.executable, '-c', {late!r}]); time.sleep(30)"
    )
    with pytest.raises(PermanentError, match="timed out"):
        SubprocessRunner().run([_PYTHON, "-c", parent], tmp_path, 0.5)
    time.sleep(2.5)
    assert not marker.exists()


def test_empty_args_raise_contract_violation(tmp_path: Path) -> None:
    with pytest.raises(ContractViolation):
        SubprocessRunner().run([], tmp_path, _TIMEOUT)


@pytest.mark.parametrize("inherited", [None, {"EXTRA": "1"}])
def test_git_repository_location_is_never_inherited(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, inherited: dict[str, str] | None
) -> None:
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        monkeypatch.setenv(name, str(tmp_path / "outer"))
    script = (
        "import os; print(','.join(os.environ.get(n, '-') for n in "
        "('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_COMMON_DIR')))"
    )

    result = SubprocessRunner().run([sys.executable, "-c", script], tmp_path, 10, inherited)

    assert result.stdout.strip() == "-,-,-,-"


def test_git_repository_location_can_be_set_explicitly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIT_DIR", "/outer")
    script = "import os; print(os.environ['GIT_DIR'])"

    result = SubprocessRunner().run(
        [sys.executable, "-c", script], tmp_path, 10, {"GIT_DIR": "/explicit"}
    )

    assert result.stdout.strip() == "/explicit"
