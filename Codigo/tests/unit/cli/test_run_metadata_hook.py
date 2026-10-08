"""O laço dos comandos grava os metadados da execução depois de cada etapa (protocolo 7.11)."""

import pytest

from revarq.application.unit_of_work import RunSummary
from revarq.cli.common import run_stage
from revarq.domain.errors import PermanentError
from tests.fakes.fake_container import FakeStage, install_fake_container

_STAGE = "demo-stage"


def _run() -> int:
    return run_stage([], "test command", lambda container: container.collect_releases(), _STAGE)


def test_a_clean_run_records_its_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    summary = RunSummary(("u1",), (), ())
    container = install_fake_container(monkeypatch, FakeStage(summary))

    assert _run() == 0

    assert container.recorded == [(_STAGE, summary)]


def test_a_run_with_failed_units_records_its_metadata_and_still_exits_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    summary = RunSummary((), (), ("acme__widgets",))
    container = install_fake_container(monkeypatch, FakeStage(summary))

    assert _run() == 1

    assert container.recorded == [(_STAGE, summary)]


def test_an_aborted_stage_records_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    container = install_fake_container(monkeypatch, FakeStage(error=PermanentError("boom")))

    assert _run() == 1

    assert container.recorded == []
