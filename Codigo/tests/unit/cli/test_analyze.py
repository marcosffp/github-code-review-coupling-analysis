import pytest

from revarq.cli.analyze import main as analyze
from revarq.domain.errors import ConfigurationError, ContractViolation, PermanentError
from tests.fakes.fake_container import FakeStage, install_fake_container


def test_runs_the_analysis_once_and_exits_zero(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    stage = FakeStage(result=None)
    container = install_fake_container(monkeypatch, stage)

    code = analyze(["--config", "x.toml"])

    assert code == 0
    assert container.requested == ["analyze"]
    assert stage.calls == [()]
    assert "analyze: 1 completed, 0 skipped, 0 failed" in capsys.readouterr().out


@pytest.mark.parametrize(
    "error",
    [
        ContractViolation("run revarq-compute-metrics first"),
        PermanentError("analyses failed: rq3"),
    ],
    ids=["missing-data", "failed-analysis"],
)
def test_an_aborted_stage_exits_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], error: Exception
) -> None:
    install_fake_container(monkeypatch, FakeStage(error=error))

    assert analyze([]) == 1

    assert f"analyze aborted: {error}" in capsys.readouterr().err


def test_an_invalid_configuration_exits_two(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    install_fake_container(monkeypatch, FakeStage(), config_error=ConfigurationError("bad"))

    assert analyze([]) == 2

    assert "configuration error: bad" in capsys.readouterr().err


def test_only_and_force_are_reported_as_having_no_effect(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    install_fake_container(monkeypatch, FakeStage(result=None))

    assert analyze(["--only", "acme__widgets", "--force"]) == 0

    assert "note: --only/--force have no effect on this stage" in capsys.readouterr().err
