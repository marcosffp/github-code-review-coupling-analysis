from pathlib import Path

import pytest

from revarq.adapters.preflight.pid_lock import PidFileLock
from revarq.cli.collect_prs import main as collect_prs
from revarq.cli.collect_releases import main as collect_releases
from revarq.cli.select_repos import main as select_repos
from tests.fakes.fake_container import FakeStage, install_fake_container


@pytest.mark.parametrize("command", [select_repos, collect_prs])
def test_a_second_instance_on_the_same_data_dir_exits_with_code_two(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, command: object
) -> None:
    stage = FakeStage()
    install_fake_container(monkeypatch, stage, data_dir=tmp_path)
    holder = PidFileLock(tmp_path)
    holder.acquire()
    try:
        assert command([]) == 2  # type: ignore[operator]
    finally:
        holder.release()

    assert stage.calls == []  # a etapa nem começou


def test_the_lock_is_taken_during_the_stage_and_released_after(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    seen: list[bool] = []

    class _Watching(FakeStage):
        def run(self, *args: object) -> object:
            seen.append((tmp_path / ".lock").exists())
            return super().run(*args)

    install_fake_container(monkeypatch, _Watching(), data_dir=tmp_path)

    assert select_repos([]) == 0
    assert seen == [True]
    assert not (tmp_path / ".lock").exists()


def test_a_stage_that_is_not_part_of_the_collection_does_not_take_the_lock(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install_fake_container(monkeypatch, FakeStage(), data_dir=tmp_path)
    holder = PidFileLock(tmp_path)
    holder.acquire()
    try:
        assert collect_releases([]) == 0  # roda mesmo com a coleta em andamento
    finally:
        holder.release()


def test_the_lock_is_released_even_when_the_stage_aborts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install_fake_container(monkeypatch, FakeStage(error=RuntimeError("boom")), data_dir=tmp_path)

    with pytest.raises(RuntimeError):
        select_repos([])

    assert not (tmp_path / ".lock").exists()
