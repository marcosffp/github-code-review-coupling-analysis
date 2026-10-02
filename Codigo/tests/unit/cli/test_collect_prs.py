import pytest

from revarq.application.unit_of_work import RunSummary
from revarq.cli.collect_prs import main
from tests.fakes.fake_container import FakeStage, install_fake_container


def test_runs_the_collect_pull_requests_stage_with_the_options(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stage = FakeStage()
    container = install_fake_container(monkeypatch, stage)

    code = main(["--config", "x.toml", "--force"])

    assert code == 0
    assert container.requested == ["collect_pull_requests"]
    assert stage.options.force is True


def test_failed_units_give_exit_code_one(monkeypatch: pytest.MonkeyPatch) -> None:
    container = install_fake_container(
        monkeypatch, FakeStage(RunSummary((), (), ("acme__widgets",))), {"acme__widgets": "boom"}
    )

    assert main([]) == 1
    assert container.reasons_asked_for == ["collect-pull-requests"]
