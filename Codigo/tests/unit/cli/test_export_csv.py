import pytest

from revarq.application.unit_of_work import RunSummary
from revarq.cli.export_csv import main
from revarq.domain.errors import ConfigurationError, ContractViolation
from tests.fakes.fake_container import FakeStage, install_fake_container


class _NoticeStage(FakeStage):
    def __init__(self, result: object = None, error: Exception | None = None) -> None:
        super().__init__(result, error)
        self.notice: str | None = None


def test_runs_the_export_with_no_filter_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    stage = _NoticeStage()
    container = install_fake_container(monkeypatch, stage)

    code = main(["--config", "x.toml"])

    assert code == 0
    assert container.requested == ["export_csv"]
    assert stage.calls == [(frozenset(),)]


def test_only_can_repeat_and_names_schemas(monkeypatch: pytest.MonkeyPatch) -> None:
    stage = _NoticeStage()
    install_fake_container(monkeypatch, stage)

    assert main(["--only", "repos", "--only", "reviews"]) == 0

    assert stage.calls == [(frozenset({"repos", "reviews"}),)]


def test_a_schema_name_that_is_not_a_repository_id_is_accepted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stage = _NoticeStage()
    install_fake_container(monkeypatch, stage)

    assert main(["--only", "comentarios_conversa"]) == 0


def test_the_summary_is_printed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    install_fake_container(monkeypatch, _NoticeStage(RunSummary(("a", "b"), ("c",), ())))

    main([])

    assert "export-csv: 2 completed, 1 skipped, 0 failed" in capsys.readouterr().out


def test_the_notice_of_the_stage_is_printed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    stage = _NoticeStage()
    stage.notice = "the data is already CSV"
    install_fake_container(monkeypatch, stage)

    main([])

    assert "the data is already CSV" in capsys.readouterr().out


def test_failed_files_give_exit_code_one_and_are_listed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    install_fake_container(monkeypatch, _NoticeStage(RunSummary((), (), ("repos_P1: bad header",))))

    assert main([]) == 1
    assert "failed repos_P1: bad header" in capsys.readouterr().out


def test_an_unknown_schema_gives_exit_code_two(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    install_fake_container(
        monkeypatch, _NoticeStage(error=ConfigurationError("unknown schema 'x'"))
    )

    assert main(["--only", "x"]) == 2
    assert "configuration error: unknown schema 'x'" in capsys.readouterr().err


def test_an_aborted_export_gives_exit_code_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    install_fake_container(monkeypatch, _NoticeStage(error=ContractViolation("broken")))

    assert main([]) == 1
    assert "export-csv aborted: broken" in capsys.readouterr().err


def test_a_bad_option_exits_with_the_argparse_code() -> None:
    with pytest.raises(SystemExit) as raised:
        main(["--no-such-option"])

    assert raised.value.code == 2
