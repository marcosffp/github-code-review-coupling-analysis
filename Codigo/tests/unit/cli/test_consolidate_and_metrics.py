from collections.abc import Callable, Sequence

import pytest

from revarq.cli.compute_metrics import main as compute_metrics
from revarq.cli.consolidate import main as consolidate
from revarq.domain.errors import ContractViolation
from tests.fakes.fake_container import FakeStage, install_fake_container

type _Main = Callable[[Sequence[str] | None], int]

_COMMANDS = [
    pytest.param(consolidate, "consolidate", id="consolidate"),
    pytest.param(compute_metrics, "compute_metrics", id="compute-metrics"),
]


@pytest.mark.parametrize(("main", "method"), _COMMANDS)
def test_runs_the_stage_once_and_exits_zero(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    main: _Main,
    method: str,
) -> None:
    stage = FakeStage(result=None)
    container = install_fake_container(monkeypatch, stage)

    code = main(["--config", "x.toml"])

    assert code == 0
    assert container.requested == [method]
    assert stage.calls == [()]
    assert "1 completed, 0 skipped, 0 failed" in capsys.readouterr().out


@pytest.mark.parametrize(("main", "method"), _COMMANDS)
def test_an_aborted_stage_exits_one(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    main: _Main,
    method: str,
) -> None:
    install_fake_container(monkeypatch, FakeStage(error=ContractViolation("run it first")))

    code = main([])

    assert code == 1
    assert "aborted: run it first" in capsys.readouterr().err


@pytest.mark.parametrize(("main", "method"), _COMMANDS)
def test_only_and_force_are_reported_as_having_no_effect(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    main: _Main,
    method: str,
) -> None:
    install_fake_container(monkeypatch, FakeStage(result=None))

    assert main(["--only", "acme__widgets", "--force"]) == 0

    assert "note: --only/--force have no effect on this stage" in capsys.readouterr().err
