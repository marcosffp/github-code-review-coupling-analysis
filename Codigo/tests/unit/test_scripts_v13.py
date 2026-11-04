"""Scripts do fluxo v1.3 (``coletar.sh``, ``medir.sh``, ``fechar.sh``) com executáveis falsos."""

import os
import shutil
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
_COMMANDS = (
    "revarq-preflight",
    "revarq-select-repos",
    "revarq-collect-snapshots",
    "revarq-define-modules",
    "revarq-extract-snapshot-edges",
    "revarq-consolidate",
    "revarq-compute-study-metrics",
    "revarq-analyze",
    "revarq-export-csv",
)
_CALENDAR = '\n[study]\nwindow_end = "2026-10-23"\nsnapshot_grid = "calendar"\n'
_FROZEN = '\n[preflight]\nexpected_config_hash = "a"\nexpected_bots_hash = "b"\n'

_FAKE_COMMAND = r"""#!/usr/bin/env bash
name=$(basename "$0")
printf '%s %s\n' "$name" "$*" >>"$FAKE_LOG"
if [[ -n "${FAKE_FAIL-}" ]]; then
    IFS=: read -r target code times <<<"$FAKE_FAIL"
    if [[ $name == "$target" ]]; then
        counter="$FAKE_LOG.$name"
        done=$(cat "$counter" 2>/dev/null || echo 0)
        if [[ -z $times || $done -lt $times ]]; then
            echo $((done + 1)) >"$counter"
            exit "$code"
        fi
    fi
fi
exit 0
"""
_FAKE_UV = """#!/usr/bin/env bash
[[ $1 == run ]] || exit 64
shift
exec "$@"
"""
_needs_bash = pytest.mark.skipif(shutil.which("bash") is None, reason="bash is not installed")


@dataclass(frozen=True)
class Outcome:
    returncode: int
    stderr: str
    calls: list[str]
    log: Path


def _executable(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _executable(bin_dir / "uv", _FAKE_UV)
    for command in _COMMANDS:
        _executable(bin_dir / command, _FAKE_COMMAND)
    project = tmp_path / "project"
    project.mkdir()
    (project / "revarq.toml").write_text(
        '[run]\ndata_dir = "data"\nmember = "P1"\n' + _CALENDAR + _FROZEN, encoding="utf-8"
    )
    return tmp_path


def _config(workspace: Path, text: str) -> None:
    (workspace / "project" / "revarq.toml").write_text(text, encoding="utf-8")


def _run(workspace: Path, script: str, **env: str) -> Outcome:
    environment = {k: v for k, v in os.environ.items() if not k.startswith(("REVARQ_", "FAKE_"))}
    environment["PATH"] = f"{workspace / 'bin'}{os.pathsep}{environment['PATH']}"
    environment["FAKE_LOG"] = str(workspace / "fake.log")
    environment["REVARQ_AWAKE"] = "1"  # sem relançar sob caffeinate nos testes
    environment["REVARQ_BUILD_LIST"] = "1"  # sem a lista oficial; os testes da trava mudam isto
    environment["REVARQ_ALLOW_EARLY"] = "1"  # sem esperar o corte; os testes da trava mudam isto
    environment.update(env)
    result = subprocess.run(
        [str(_SCRIPTS / script), str(workspace / "project" / "revarq.toml")],
        env=environment,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    log = workspace / "fake.log"
    calls = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
    return Outcome(result.returncode, result.stderr, calls, workspace / "project" / "data" / "logs")


def _names(outcome: Outcome) -> list[str]:
    return [line.split(" ")[0] for line in outcome.calls]


@_needs_bash
def test_measurement_runs_the_snapshot_chain_in_order(workspace: Path) -> None:
    outcome = _run(workspace, "medir.sh")

    assert outcome.returncode == 0, outcome.stderr
    assert _names(outcome) == [
        "revarq-collect-snapshots",
        "revarq-define-modules",
        "revarq-extract-snapshot-edges",
    ]
    assert "measurement completed" in (outcome.log / "medir.log").read_text()


@_needs_bash
def test_closing_runs_consolidation_metrics_analysis_and_export_in_order(workspace: Path) -> None:
    outcome = _run(workspace, "fechar.sh")

    assert outcome.returncode == 0, outcome.stderr
    assert _names(outcome) == [
        "revarq-consolidate",
        "revarq-compute-study-metrics",
        "revarq-analyze",
        "revarq-export-csv",
    ]


@_needs_bash
@pytest.mark.parametrize("script", ["medir.sh", "fechar.sh", "coletar.sh"])
def test_without_the_calendar_nothing_runs(workspace: Path, script: str) -> None:
    _config(workspace, '[run]\ndata_dir = "data"\nmember = "P1"\n' + _FROZEN)

    outcome = _run(workspace, script)

    assert outcome.returncode == 2
    assert 'snapshot_grid = "calendar"' in outcome.stderr
    assert outcome.calls == []


@_needs_bash
def test_the_collection_refuses_an_unfrozen_configuration(workspace: Path) -> None:
    _config(workspace, '[run]\ndata_dir = "data"\nmember = "P1"\n' + _CALENDAR)

    outcome = _run(workspace, "coletar.sh")

    assert outcome.returncode == 2
    assert "revarq-freeze-config" in outcome.stderr
    assert outcome.calls == []


@_needs_bash
def test_the_collection_runs_the_preflight_before_the_funnel(workspace: Path) -> None:
    outcome = _run(workspace, "coletar.sh")

    assert outcome.returncode == 0, outcome.stderr
    assert _names(outcome)[:2] == ["revarq-preflight", "revarq-select-repos"]


@_needs_bash
def test_a_failed_preflight_stops_before_any_collection(workspace: Path) -> None:
    outcome = _run(workspace, "coletar.sh", FAKE_FAIL="revarq-preflight:2")

    assert outcome.returncode == 2
    assert _names(outcome) == ["revarq-preflight"]


@_needs_bash
def test_the_unfrozen_check_and_the_preflight_can_be_skipped_for_tests(workspace: Path) -> None:
    _config(workspace, '[run]\ndata_dir = "data"\nmember = "P1"\n' + _CALENDAR)

    outcome = _run(workspace, "coletar.sh", REVARQ_ALLOW_UNFROZEN="1", REVARQ_SKIP_PREFLIGHT="1")

    assert outcome.returncode == 0, outcome.stderr
    assert _names(outcome) == ["revarq-select-repos"]


@_needs_bash
def test_the_collection_refuses_to_run_without_the_official_candidate_list(
    workspace: Path,
) -> None:
    outcome = _run(workspace, "coletar.sh", REVARQ_BUILD_LIST="0")

    assert outcome.returncode == 2
    assert "lista_r1.py install" in outcome.stderr
    assert outcome.calls == []


@_needs_bash
def test_the_collection_runs_once_the_official_list_is_installed(workspace: Path) -> None:
    data = workspace / "project" / "data"
    installed = subprocess.run(
        ["python3", "-I", str(_SCRIPTS / "lista_r1.py"), "install", str(data)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert installed.returncode == 0, installed.stderr

    outcome = _run(workspace, "coletar.sh", REVARQ_BUILD_LIST="0")

    assert outcome.returncode == 0, outcome.stderr
    assert _names(outcome)[:2] == ["revarq-preflight", "revarq-select-repos"]


def _open_window(workspace: Path) -> None:
    _config(
        workspace,
        '[run]\ndata_dir = "data"\nmember = "P1"\n'
        + _CALENDAR.replace("2026-10-23", "2999-01-01")
        + _FROZEN,
    )


@_needs_bash
def test_the_collection_may_start_before_the_cutoff_and_says_how_to_complete_it(
    workspace: Path,
) -> None:
    _open_window(workspace)

    outcome = _run(workspace, "coletar.sh", REVARQ_ALLOW_EARLY="0")

    assert outcome.returncode == 0, outcome.stderr
    assert _names(outcome)[:2] == ["revarq-preflight", "revarq-select-repos"]
    assert "early collection" in (outcome.log / "coletar.log").read_text()
    assert "complementar.sh" in (outcome.log / "coletar.log").read_text()


@_needs_bash
@pytest.mark.parametrize("script", ["medir.sh", "fechar.sh", "complementar.sh"])
def test_the_steps_that_need_the_cutoff_snapshot_wait_for_it(workspace: Path, script: str) -> None:
    _open_window(workspace)

    outcome = _run(workspace, script, REVARQ_ALLOW_EARLY="0")

    assert outcome.returncode == 2
    assert "has not passed yet" in outcome.stderr
    assert outcome.calls == []


@_needs_bash
def test_the_complement_reruns_the_selection_with_force_after_the_cutoff(
    workspace: Path,
) -> None:
    _config(
        workspace,
        '[run]\ndata_dir = "data"\nmember = "P1"\n'
        + _CALENDAR.replace("2026-10-23", "2020-01-01")
        + _FROZEN,
    )

    outcome = _run(workspace, "complementar.sh", REVARQ_ALLOW_EARLY="0")

    assert outcome.returncode == 0, outcome.stderr
    assert _names(outcome) == ["revarq-select-repos"]
    assert "--force" in outcome.calls[0]
    assert "complement completed" in (outcome.log / "complementar.log").read_text()


@_needs_bash
def test_the_complement_also_needs_the_official_list(workspace: Path) -> None:
    _config(
        workspace,
        '[run]\ndata_dir = "data"\nmember = "P1"\n'
        + _CALENDAR.replace("2026-10-23", "2020-01-01")
        + _FROZEN,
    )

    outcome = _run(workspace, "complementar.sh", REVARQ_ALLOW_EARLY="0", REVARQ_BUILD_LIST="0")

    assert outcome.returncode == 2
    assert outcome.calls == []


@_needs_bash
def test_the_collection_runs_after_the_window_has_closed(workspace: Path) -> None:
    _config(
        workspace,
        '[run]\ndata_dir = "data"\nmember = "P1"\n'
        + _CALENDAR.replace("2026-10-23", "2020-01-01")
        + _FROZEN,
    )

    outcome = _run(workspace, "coletar.sh", REVARQ_ALLOW_EARLY="0")

    assert outcome.returncode == 0, outcome.stderr
    assert _names(outcome)[:2] == ["revarq-preflight", "revarq-select-repos"]


@_needs_bash
def test_a_failing_stage_is_retried_and_then_the_chain_continues(workspace: Path) -> None:
    outcome = _run(workspace, "fechar.sh", FAKE_FAIL="revarq-compute-study-metrics:1:1")

    assert outcome.returncode == 0, outcome.stderr
    assert _names(outcome).count("revarq-compute-study-metrics") == 2
    assert _names(outcome)[-2:] == ["revarq-analyze", "revarq-export-csv"]


@_needs_bash
def test_a_stage_that_keeps_failing_stops_the_chain_with_its_code(workspace: Path) -> None:
    outcome = _run(workspace, "medir.sh", FAKE_FAIL="revarq-define-modules:1", REVARQ_RETRIES="1")

    assert outcome.returncode == 1
    assert _names(outcome) == [
        "revarq-collect-snapshots",
        "revarq-define-modules",
        "revarq-define-modules",
    ]


@_needs_bash
def test_exit_2_is_never_retried(workspace: Path) -> None:
    outcome = _run(workspace, "fechar.sh", FAKE_FAIL="revarq-consolidate:2")

    assert outcome.returncode == 2
    assert _names(outcome) == ["revarq-consolidate"]


@_needs_bash
def test_jobs_are_forwarded_to_the_measurement_stages(workspace: Path) -> None:
    outcome = _run(workspace, "medir.sh", REVARQ_JOBS="4")

    assert all("--jobs 4" in line for line in outcome.calls)
    bad = _run(workspace, "medir.sh", REVARQ_JOBS="99")
    assert bad.returncode == 2


@_needs_bash
def test_exit_3_fail_fast_is_never_retried(workspace: Path) -> None:
    outcome = _run(workspace, "fechar.sh", FAKE_FAIL="revarq-consolidate:3")

    assert outcome.returncode == 3
    assert _names(outcome) == ["revarq-consolidate"]
