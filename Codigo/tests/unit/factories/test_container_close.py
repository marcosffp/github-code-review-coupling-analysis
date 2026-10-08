"""``Container.close``: fecha tudo, mesmo com erro, e deixa o checkpoint determinístico."""

from pathlib import Path

import httpx
import pytest

from revarq.domain.models.member import Member
from revarq.domain.models.progress_status import ProgressStatus
from revarq.factories.container import Container, ContainerOverrides
from tests.fakes.app_config_builders import build_app_config
from tests.fakes.fake_clock import FakeClock
from tests.fakes.threads import run_in_threads

_MEMBER = Member.P5


class _Transport(httpx.BaseTransport):
    def __init__(self) -> None:
        self.closed = False

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={})

    def close(self) -> None:
        self.closed = True


def test_close_closes_http_and_storage_even_if_the_progress_close_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    transport = _Transport()
    config = build_app_config(tmp_path, _MEMBER, "sqlite")
    overrides = ContainerOverrides(clock=FakeClock(), transport=transport)
    container = Container(config, {"GITHUB_TOKENS": "token-1"}, overrides)
    container.collect_releases()
    container.progress.mark("stage", "unit", ProgressStatus.OK)
    storage_closed: list[bool] = []

    def failing_progress_close() -> None:
        raise OSError("disk full")

    monkeypatch.setattr(container.progress, "close", failing_progress_close)
    monkeypatch.setattr(container.storage, "close", lambda: storage_closed.append(True))

    with pytest.raises(OSError, match="disk full"):
        container.close()

    assert transport.closed
    assert storage_closed == [True]


def test_close_reraises_the_first_error_after_closing_everything(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = build_app_config(tmp_path, _MEMBER, "sqlite")
    container = Container(config, {}, ContainerOverrides(clock=FakeClock()))
    container.progress.mark("stage", "unit", ProgressStatus.OK)
    closed: list[str] = []

    def boom(name: str) -> None:
        closed.append(name)
        raise OSError(name)

    monkeypatch.setattr(container.progress, "close", lambda: boom("progress"))
    monkeypatch.setattr(container.storage, "close", lambda: boom("storage"))

    with pytest.raises(OSError, match="progress"):
        container.close()

    assert closed == ["progress", "storage"]


def _progress_bytes(directory: Path, order: list[int], threads: int) -> bytes:
    directory.mkdir()
    config = build_app_config(directory, _MEMBER)
    with Container(config, {}, ContainerOverrides(clock=FakeClock())) as container:
        progress = container.progress

        def work(index: int) -> None:
            for unit in order[index::threads]:
                progress.mark("collect-prs", f"repo-{unit:02d}", ProgressStatus.OK)

        run_in_threads(threads, work)
    return (config.run.data_dir / "logs" / "progresso_P5.csv").read_bytes()


def test_progress_file_bytes_do_not_depend_on_the_order_or_threads_through_close(
    tmp_path: Path,
) -> None:
    units = list(range(24))

    serial = _progress_bytes(tmp_path / "serial", units, 1)
    parallel = _progress_bytes(tmp_path / "parallel", list(reversed(units)), 4)

    assert parallel == serial
    assert serial.count(b"\n") == len(units) + 1
