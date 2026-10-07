"""Testes dos scripts de execução, com executáveis ``revarq-*`` falsos num ``PATH`` temporário."""

import os
import re
import shutil
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
_SH = _SCRIPTS / "run_pipeline.sh"
_FISH = _SCRIPTS / "run_pipeline.fish"

_MEMBERS = ("P1", "P2", "P3", "P4", "P5", "P6")
_MEMBER_CHAIN = (
    "revarq-collect-releases",
    "revarq-check-repo",
    "revarq-collect-prs",
    "revarq-extract-edges",
    "revarq-aggregate-coupling",
    "revarq-compute-delta",
    "revarq-validate",
)
_FINAL_STAGES = ("revarq-consolidate", "revarq-compute-metrics", "revarq-analyze")
_ALL_COMMANDS = ("revarq-select-repos", *_MEMBER_CHAIN, *_FINAL_STAGES)

_FAKE_COMMAND = r"""#!/usr/bin/env bash
name=$(basename "$0")
config=''
jobs=''
while [[ $# -gt 0 ]]; do
    case $1 in
        --config) config=$2; shift 2 ;;
        --jobs) jobs=$2; shift 2 ;;
        *) shift ;;
    esac
done
member=$(sed -n 's/^member[[:space:]]*=[[:space:]]*"\(P[1-6]\)".*/\1/p' "$config")
record() { printf '%s %s %s %s\n' "$name" "$member" "$1" "$jobs" >>"$FAKE_LOG"; }
record start
if [[ -n "${FAKE_SLEEP-}" && $name == "${FAKE_SLEEP_COMMAND-}" ]]; then
    sleep "$FAKE_SLEEP"
fi
if [[ -n "${FAKE_RENDEZVOUS_COMMAND-}" && $name == "$FAKE_RENDEZVOUS_COMMAND" ]]; then
    touch "$FAKE_MARKERS/$member"
    found=''
    for _ in $(seq 1 $((FAKE_RENDEZVOUS_LIMIT * 20))); do
        for marker in "$FAKE_MARKERS"/*; do
            if [[ -e $marker && $(basename "$marker") != "$member" ]]; then
                found=yes
            fi
        done
        [[ -n $found ]] && break
        sleep 0.05
    done
    if [[ -z $found ]]; then
        record timeout
        exit 1
    fi
fi
sleep 0.02
if [[ -n "${FAKE_FAIL_COUNTER-}" && $name == "${FAKE_FAIL_COMMAND-}" \
    && $member == "${FAKE_FAIL_MEMBER-}" ]]; then
    if [[ ! -e $FAKE_FAIL_COUNTER ]]; then
        touch "$FAKE_FAIL_COUNTER"
        record fail
        exit 1
    fi
elif [[ $name == "${FAKE_FAIL_COMMAND-}" && $member == "${FAKE_FAIL_MEMBER-}" ]]; then
    record fail
    exit 1
fi
record end
"""

_FAKE_UV = """#!/usr/bin/env bash
[[ $1 == run ]] || exit 64
shift
exec "$@"
"""

_needs_bash = pytest.mark.skipif(shutil.which("bash") is None, reason="bash is not installed")
_needs_fish = pytest.mark.skipif(shutil.which("fish") is None, reason="fish is not installed")


@dataclass(frozen=True)
class Event:
    command: str
    member: str
    kind: str
    jobs: str


@dataclass(frozen=True)
class Outcome:
    returncode: int
    stdout: str
    stderr: str
    events: list[Event]
    logs: Path


def _write_executable(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _write_executable(bin_dir / "uv", _FAKE_UV)
    for command in _ALL_COMMANDS:
        _write_executable(bin_dir / command, _FAKE_COMMAND)
    (tmp_path / "markers").mkdir()
    project = tmp_path / "project"
    project.mkdir()
    (project / "revarq.toml").write_text(
        '[run]\ndata_dir = "data"\nmember = "P1"\n', encoding="utf-8"
    )
    return tmp_path


def _run_script(workspace: Path, **env: str) -> Outcome:
    environment = {k: v for k, v in os.environ.items() if not k.startswith(("REVARQ_", "FAKE_"))}
    environment["PATH"] = f"{workspace / 'bin'}{os.pathsep}{environment['PATH']}"
    environment["FAKE_LOG"] = str(workspace / "fake.log")
    environment["FAKE_MARKERS"] = str(workspace / "markers")
    environment.update(env)
    result = subprocess.run(
        [str(_SH), str(workspace / "project" / "revarq.toml")],
        env=environment,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    log = workspace / "fake.log"
    lines = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
    events = [Event(*line.split(" ")) for line in lines]
    return Outcome(
        result.returncode,
        result.stdout,
        result.stderr,
        events,
        workspace / "project" / "data" / "logs",
    )


def _commands(outcome: Outcome, member: str, kind: str = "start") -> list[str]:
    return [e.command for e in outcome.events if e.member == member and e.kind == kind]


@_needs_bash
def test_serial_run_orders_stages(workspace: Path) -> None:
    outcome = _run_script(workspace)

    assert outcome.returncode == 0, outcome.stderr
    starts = [e.command for e in outcome.events if e.kind == "start"]
    assert starts[0] == "revarq-select-repos"
    assert starts[-3:] == list(_FINAL_STAGES)
    for member in _MEMBERS:
        chain = [c for c in _commands(outcome, member) if c in _MEMBER_CHAIN]
        assert chain == list(_MEMBER_CHAIN)
    assert (outcome.logs / "orquestrador.log").read_text().count("pipeline completed") == 1


@_needs_bash
def test_parallel_run_keeps_the_order_inside_each_member(workspace: Path) -> None:
    outcome = _run_script(workspace, REVARQ_MEMBER_JOBS="3")

    assert outcome.returncode == 0, outcome.stderr
    assert outcome.events[0].command == "revarq-select-repos"
    assert [e.kind for e in outcome.events[:2]] == ["start", "end"]
    assert {e.command for e in outcome.events[:2]} == {"revarq-select-repos"}
    for member in _MEMBERS:
        chain = [e for e in outcome.events if e.member == member and e.command in _MEMBER_CHAIN]
        assert [e.command for e in chain if e.kind == "start"] == list(_MEMBER_CHAIN)
        assert [e.command for e in chain if e.kind == "end"] == list(_MEMBER_CHAIN)
        for command in _MEMBER_CHAIN:
            assert chain.index(Event(command, member, "start", "")) < chain.index(
                Event(command, member, "end", "")
            )
    last_chain_end = max(
        i
        for i, e in enumerate(outcome.events)
        if e.command == "revarq-validate" and e.kind == "end"
    )
    final_starts = [i for i, e in enumerate(outcome.events) if e.command in _FINAL_STAGES]
    assert all(i > last_chain_end for i in final_starts)
    assert [
        outcome.events[i].command for i in final_starts if outcome.events[i].kind == "start"
    ] == list(_FINAL_STAGES)


@_needs_bash
def test_member_jobs_make_the_chains_overlap(workspace: Path) -> None:
    # Cada comando "releases" só termina quando outro integrante já chegou ao mesmo ponto.
    outcome = _run_script(
        workspace,
        REVARQ_MEMBER_JOBS="3",
        FAKE_RENDEZVOUS_COMMAND="revarq-collect-releases",
        FAKE_RENDEZVOUS_LIMIT="30",
        REVARQ_RETRIES="0",
    )

    assert outcome.returncode == 0, outcome.stderr
    assert all(e.kind != "timeout" for e in outcome.events)
    first_end = min(
        i
        for i, e in enumerate(outcome.events)
        if e.command == "revarq-collect-releases" and e.kind == "end"
    )
    started_before = {
        e.member
        for e in outcome.events[:first_end]
        if e.command == "revarq-collect-releases" and e.kind == "start"
    }
    assert len(started_before) >= 2


@_needs_bash
def test_serial_run_never_overlaps(workspace: Path) -> None:
    outcome = _run_script(
        workspace,
        FAKE_RENDEZVOUS_COMMAND="revarq-collect-releases",
        FAKE_RENDEZVOUS_LIMIT="1",
        REVARQ_RETRIES="0",
    )

    assert outcome.returncode != 0
    assert any(e.kind == "timeout" for e in outcome.events)


@_needs_bash
def test_failure_waits_for_the_other_chains_and_skips_later_stages(workspace: Path) -> None:
    outcome = _run_script(
        workspace,
        REVARQ_MEMBER_JOBS="6",
        REVARQ_RETRIES="0",
        FAKE_FAIL_COMMAND="revarq-check-repo",
        FAKE_FAIL_MEMBER="P2",
    )

    assert outcome.returncode != 0
    assert "member chains failed: P2" in outcome.stderr
    assert _commands(outcome, "P2", "start")[-1] == "revarq-check-repo"
    for member in ("P1", "P3", "P4", "P5", "P6"):
        assert _commands(outcome, member, "end")[-1] == "revarq-validate"
    started = {e.command for e in outcome.events}
    assert started.isdisjoint(_FINAL_STAGES)


@_needs_bash
def test_failure_stops_new_chains_from_starting(workspace: Path) -> None:
    outcome = _run_script(
        workspace,
        REVARQ_MEMBER_JOBS="1",
        REVARQ_RETRIES="0",
        FAKE_FAIL_COMMAND="revarq-collect-releases",
        FAKE_FAIL_MEMBER="P1",
    )

    assert outcome.returncode != 0
    assert {e.member for e in outcome.events if e.command in _MEMBER_CHAIN} == {"P1"}
    assert "not started: P2 P3 P4 P5 P6" in outcome.stderr


@_needs_bash
def test_retry_recovers_from_a_transient_failure(workspace: Path) -> None:
    outcome = _run_script(
        workspace,
        REVARQ_MEMBER_JOBS="2",
        REVARQ_RETRIES="1",
        FAKE_FAIL_COMMAND="revarq-collect-prs",
        FAKE_FAIL_MEMBER="P3",
        FAKE_FAIL_COUNTER=str(workspace / "failed-once"),
    )

    assert outcome.returncode == 0, outcome.stderr
    assert _commands(outcome, "P3", "fail") == ["revarq-collect-prs"]
    assert _commands(outcome, "P3", "end").count("revarq-collect-prs") == 1


@_needs_bash
@pytest.mark.parametrize("value", ["0", "7", "-1", "abc", "", "1.5", "2 "])
def test_invalid_member_jobs_are_rejected(workspace: Path, value: str) -> None:
    outcome = _run_script(workspace, REVARQ_MEMBER_JOBS=value)

    assert outcome.returncode == 2
    assert "REVARQ_MEMBER_JOBS" in outcome.stderr
    assert outcome.events == []


@_needs_bash
@pytest.mark.parametrize("value", ["0", "33", "x", ""])
def test_invalid_jobs_are_rejected(workspace: Path, value: str) -> None:
    outcome = _run_script(workspace, REVARQ_JOBS=value)

    assert outcome.returncode == 2
    assert "REVARQ_JOBS" in outcome.stderr
    assert outcome.events == []


@_needs_bash
def test_jobs_become_an_option_of_every_command_that_accepts_it(workspace: Path) -> None:
    outcome = _run_script(workspace, REVARQ_JOBS="4", REVARQ_MEMBER_JOBS="6")

    assert outcome.returncode == 0, outcome.stderr
    starts = [e for e in outcome.events if e.kind == "start"]
    for event in starts:
        expected = "" if event.command in _FINAL_STAGES else "4"
        assert event.jobs == expected, event
    assert {e.command for e in starts if e.jobs == "4"} == {
        "revarq-select-repos",
        *_MEMBER_CHAIN,
    }


@_needs_bash
def test_jobs_are_not_passed_when_unset(workspace: Path) -> None:
    outcome = _run_script(workspace, REVARQ_MEMBER_JOBS="6")

    assert outcome.returncode == 0, outcome.stderr
    assert {e.jobs for e in outcome.events if e.kind == "start"} == {""}


@_needs_bash
def test_each_chain_has_its_own_log_and_the_general_log_keeps_every_event(
    workspace: Path,
) -> None:
    outcome = _run_script(workspace, REVARQ_MEMBER_JOBS="3")

    assert outcome.returncode == 0, outcome.stderr
    general = (outcome.logs / "orquestrador.log").read_text()
    for member in _MEMBERS:
        own = (outcome.logs / f"orquestrador-{member}.log").read_text()
        assert own.count("completed:") == len(_MEMBER_CHAIN)
        assert all(f"{m}: " not in own for m in _MEMBERS if m != member)
        for command in _MEMBER_CHAIN:
            assert f"completed: {member}: {command}" in general
    assert "completed: stage 11: analysis" in general


@_needs_bash
def test_heartbeat_lines_are_whole_lines_in_both_logs(workspace: Path) -> None:
    outcome = _run_script(
        workspace,
        REVARQ_MEMBER_JOBS="6",
        REVARQ_HEARTBEAT_SECONDS="1",
        FAKE_SLEEP="2.5",
        FAKE_SLEEP_COMMAND="revarq-validate",
    )

    assert outcome.returncode == 0, outcome.stderr
    pattern = re.compile(
        r"^\[[^\]]+\] (still running: (P[1-6]: revarq-[a-z-]+|stage [0-9]+: [a-z ]+) \(\d+s\))$"
    )
    for path in (outcome.logs / "orquestrador.log", outcome.logs / "orquestrador-P1.log"):
        lines = path.read_text().splitlines()
        assert all(line.startswith("[") for line in lines), path
        beats = [line for line in lines if "still running" in line]
        assert beats
        assert [b for b in beats if not pattern.match(b)] == []


@_needs_bash
def test_temporary_configs_are_removed(workspace: Path) -> None:
    outcome = _run_script(workspace, REVARQ_MEMBER_JOBS="4")

    assert outcome.returncode == 0, outcome.stderr
    assert list((workspace / "project").glob(".revarq-*.toml")) == []


@_needs_bash
def test_temporary_configs_are_removed_after_a_failure(workspace: Path) -> None:
    outcome = _run_script(
        workspace,
        REVARQ_MEMBER_JOBS="3",
        REVARQ_RETRIES="0",
        FAKE_FAIL_COMMAND="revarq-validate",
        FAKE_FAIL_MEMBER="P1",
    )

    assert outcome.returncode != 0
    assert list((workspace / "project").glob(".revarq-*.toml")) == []


@_needs_bash
def test_bash_script_has_valid_syntax() -> None:
    result = subprocess.run(["bash", "-n", str(_SH)], capture_output=True, text=True, check=False)

    assert result.returncode == 0, result.stderr


@_needs_fish
def test_fish_script_has_valid_syntax() -> None:
    result = subprocess.run(["fish", "-n", str(_FISH)], capture_output=True, text=True, check=False)

    assert result.returncode == 0, result.stderr
