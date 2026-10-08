import pytest

from revarq.application.unit_of_work import RunSummary
from revarq.cli.aggregate_module_windows import main
from tests.fakes.fake_container import FakeStage, install_fake_container


def test_runs_the_aggregate_module_windows_stage_with_the_options(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stage = FakeStage()
    container = install_fake_container(monkeypatch, stage)

    code = main(["--config", "x.toml", "--force", "--only", "acme__lib", "--jobs", "3"])

    assert code == 0
    assert container.requested == ["aggregate_module_windows"]
    assert stage.options.force is True
    assert stage.options.jobs == 3
    assert [repo.value for repo in stage.options.only] == ["acme__lib"]
    assert container.recorded[0][0] == "aggregate-module-windows"


def test_failed_units_give_exit_code_one(monkeypatch: pytest.MonkeyPatch) -> None:
    container = install_fake_container(
        monkeypatch, FakeStage(RunSummary((), (), ("acme__lib",))), {"acme__lib": "boom"}
    )

    assert main([]) == 1
    assert container.reasons_asked_for == ["aggregate-module-windows"]
