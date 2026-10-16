from pathlib import Path

import pytest

from revarq.adapters.github.http.http_metrics import HttpMetricsSnapshot
from revarq.application.stage_options import StageOptions
from revarq.application.unit_of_work import RunSummary
from revarq.cli.common import format_summary, parse_options, run_stage, single_step
from revarq.domain.errors import ConfigurationError, ContractViolation, PermanentError
from revarq.domain.models.repo_id import RepoId
from tests.fakes.fake_container import FakeStage, install_fake_container

_DESCRIPTION = "test command"
_STAGE = "demo-stage"


def _run(argv: list[str]) -> int:
    return run_stage(argv, _DESCRIPTION, lambda container: container.collect_releases(), _STAGE)


def test_defaults_are_the_local_config_and_no_selection() -> None:
    args = parse_options([], _DESCRIPTION)

    assert args.config_path == Path("revarq.toml")
    assert args.options == StageOptions()


def test_jobs_option_sets_the_worker_count() -> None:
    assert parse_options(["--jobs", "4"], _DESCRIPTION).options.jobs == 4


@pytest.mark.parametrize("value", ["0", "33", "abc", "-2", "1.5"])
def test_invalid_jobs_exits_with_the_argparse_code(
    value: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as raised:
        parse_options(["--jobs", value], _DESCRIPTION)

    assert raised.value.code == 2
    assert "jobs" in capsys.readouterr().err


def test_the_toml_jobs_is_used_when_the_option_is_absent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stage = FakeStage()
    install_fake_container(monkeypatch, stage, jobs=6)

    assert _run([]) == 0
    assert stage.options.jobs == 6


def test_the_jobs_option_overrides_the_toml(monkeypatch: pytest.MonkeyPatch) -> None:
    stage = FakeStage()
    install_fake_container(monkeypatch, stage, jobs=6)

    assert _run(["--jobs", "2"]) == 0
    assert stage.options.jobs == 2


def test_explicit_jobs_one_still_overrides_the_toml(monkeypatch: pytest.MonkeyPatch) -> None:
    stage = FakeStage()
    install_fake_container(monkeypatch, stage, jobs=6)

    assert _run(["--jobs", "1"]) == 0
    assert stage.options.jobs == 1


def test_config_option_sets_the_path() -> None:
    assert parse_options(["--config", "x/a.toml"], _DESCRIPTION).config_path == Path("x/a.toml")


def test_only_can_repeat_and_becomes_repo_ids() -> None:
    args = parse_options(["--only", "acme__widgets", "--only", "other__repo"], _DESCRIPTION)

    assert args.options.only == {RepoId("acme", "widgets"), RepoId("other", "repo")}


def test_force_option_sets_the_flag() -> None:
    assert parse_options(["--force"], _DESCRIPTION).options.force is True


def test_invalid_only_exits_with_the_argparse_code(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as raised:
        parse_options(["--only", "not-an-id"], _DESCRIPTION)

    assert raised.value.code == 2
    assert "invalid repository identifier" in capsys.readouterr().err


def test_summary_counts_and_lists_failed_units_with_reasons() -> None:
    summary = RunSummary(("a", "b"), ("c",), ("d", "e"))

    text = format_summary(_STAGE, summary, {"d": "boom\n  again"})

    assert text.splitlines() == [
        "demo-stage: 2 completed, 1 skipped, 2 failed",
        "  failed d: boom again",
        "  failed e",
    ]


def test_summary_without_failures_is_one_line() -> None:
    assert format_summary(_STAGE, RunSummary(("a",), (), ()), {}) == (
        "demo-stage: 1 completed, 0 skipped, 0 failed"
    )


def test_a_clean_run_exits_zero_and_prints_the_summary(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    stage = FakeStage(RunSummary(("u1",), (), ()))
    container = install_fake_container(monkeypatch, stage)

    code = _run(["--only", "acme__widgets", "--force"])

    assert code == 0
    assert container.requested == ["collect_releases"]
    assert stage.options == StageOptions(frozenset({RepoId("acme", "widgets")}), True)
    assert container.closed
    assert container.reasons_asked_for == []
    assert capsys.readouterr().out.strip() == "demo-stage: 1 completed, 0 skipped, 0 failed"


def test_the_http_metrics_line_follows_the_summary(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    snapshot = HttpMetricsSnapshot(10, 4, 1, 2.0, 0, 0.0)
    install_fake_container(monkeypatch, FakeStage(), metrics=snapshot)

    assert _run([]) == 0

    assert capsys.readouterr().out.splitlines() == [
        "demo-stage: 1 completed, 0 skipped, 0 failed",
        snapshot.render(),
    ]


def test_no_metrics_line_without_github(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    install_fake_container(monkeypatch, FakeStage(), metrics=None)

    assert _run([]) == 0

    assert "http:" not in capsys.readouterr().out


def test_failed_units_exit_one_with_their_reasons(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    stage = FakeStage(RunSummary((), (), ("acme__widgets",)))
    container = install_fake_container(monkeypatch, stage, {"acme__widgets": "no tags"})

    code = _run([])

    assert code == 1
    assert container.reasons_asked_for == [_STAGE]
    assert "failed acme__widgets: no tags" in capsys.readouterr().out


def test_configuration_error_exits_two_with_the_message_on_stderr(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    install_fake_container(monkeypatch, FakeStage(), config_error=ConfigurationError("bad toml"))

    code = _run([])

    captured = capsys.readouterr()
    assert code == 2
    assert captured.err.strip() == "configuration error: bad toml"
    assert captured.out == ""


@pytest.mark.parametrize("error", [ContractViolation("bad data"), PermanentError("bad data")])
def test_an_aborted_stage_exits_one_with_the_message_on_stderr(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], error: Exception
) -> None:
    container = install_fake_container(monkeypatch, FakeStage(error=error))

    code = _run([])

    assert code == 1
    assert container.closed
    assert capsys.readouterr().err.strip() == "demo-stage aborted: bad data"


def test_single_step_runs_the_action_once_and_reports_one_unit() -> None:
    calls: list[str] = []

    summary = single_step("consolidate", lambda: calls.append("run")).run(StageOptions())

    assert calls == ["run"]
    assert summary == RunSummary(("consolidate",), (), ())


def test_an_unexpected_error_is_not_turned_into_an_exit_code(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_fake_container(monkeypatch, FakeStage(error=RuntimeError("bug")))

    with pytest.raises(RuntimeError, match="bug"):
        _run([])


@pytest.mark.parametrize(
    "options",
    [StageOptions(only=frozenset({RepoId("acme", "widgets")})), StageOptions(force=True)],
)
def test_single_step_warns_that_the_options_have_no_effect(
    options: StageOptions, capsys: pytest.CaptureFixture[str]
) -> None:
    single_step("consolidate", lambda: None).run(options)

    assert capsys.readouterr().err == "note: --only/--force have no effect on this stage\n"


def test_single_step_is_silent_without_options(capsys: pytest.CaptureFixture[str]) -> None:
    single_step("consolidate", lambda: None).run(StageOptions())

    assert capsys.readouterr().err == ""


def test_jobs_zero_in_the_toml_asks_the_container_for_the_automatic_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stage = FakeStage()
    container = install_fake_container(monkeypatch, stage, jobs=0)
    container.automatic_jobs = 7

    assert _run([]) == 0
    assert stage.options.jobs == 7


def test_the_jobs_option_beats_the_automatic_count(monkeypatch: pytest.MonkeyPatch) -> None:
    stage = FakeStage()
    install_fake_container(monkeypatch, stage, jobs=0)

    assert _run(["--jobs", "2"]) == 0
    assert stage.options.jobs == 2
