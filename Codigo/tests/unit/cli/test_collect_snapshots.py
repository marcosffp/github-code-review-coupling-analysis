import pytest

from revarq.application.unit_of_work import RunSummary
from revarq.cli.collect_snapshots import main
from revarq.domain.errors import ConfigurationError
from tests.fakes.fake_container import FakeStage, install_fake_container


def test_runs_the_collect_snapshots_stage_with_the_options(monkeypatch: pytest.MonkeyPatch) -> None:
    stage = FakeStage()
    container = install_fake_container(monkeypatch, stage)

    code = main(["--config", "x.toml", "--force", "--jobs", "3", "--only", "acme__widgets"])

    assert code == 0
    assert container.requested == ["collect_snapshots"]
    assert stage.options.force is True
    assert stage.options.jobs == 3


def test_failed_units_give_exit_code_one(monkeypatch: pytest.MonkeyPatch) -> None:
    container = install_fake_container(
        monkeypatch,
        FakeStage(RunSummary((), (), ("acme__widgets@W01",))),
        {"acme__widgets@W01": "boom"},
    )

    assert main([]) == 1
    assert container.reasons_asked_for == ["collect-snapshots"]


def test_a_missing_window_end_gives_exit_code_two(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    error = ConfigurationError("study.window_end is required by this stage")
    install_fake_container(monkeypatch, FakeStage(error=error))

    assert main([]) == 2
    assert "study.window_end is required" in capsys.readouterr().err
