import pytest

from revarq.cli.validate import main
from revarq.domain.validation.validation_report import ValidationReport
from revarq.domain.validation.violation import Violation
from tests.fakes.fake_container import FakeStage, install_fake_container

_VIOLATION = Violation("starter_has_all_releases", "releases.csv", "acme__widgets", "missing R5")


def test_a_passing_report_exits_zero(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    container = install_fake_container(monkeypatch, FakeStage(ValidationReport(())))

    code = main(["--config", "x.toml"])

    assert code == 0
    assert container.requested == ["validate_data"]
    assert capsys.readouterr().out.strip() == "validate: 1 completed, 0 skipped, 0 failed"


def test_a_failing_report_exits_one_and_lists_the_violations(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    install_fake_container(monkeypatch, FakeStage(ValidationReport((_VIOLATION,))))

    code = main([])

    out = capsys.readouterr().out
    assert code == 1
    assert "0 completed, 0 skipped, 1 failed" in out
    assert "failed [starter_has_all_releases] releases.csv acme__widgets: missing R5" in out


def test_only_and_force_are_reported_as_having_no_effect(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    install_fake_container(monkeypatch, FakeStage(ValidationReport(())))

    assert main(["--force"]) == 0

    assert "note: --only/--force have no effect on this stage" in capsys.readouterr().err
