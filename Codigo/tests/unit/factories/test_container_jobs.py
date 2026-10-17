"""``jobs = 0`` (automático) e o limite de extrações locais."""

from dataclasses import replace
from pathlib import Path
from typing import Any

import httpx
import pytest

from revarq.config.app_config import AUTO, RunConfig
from revarq.domain.errors import ConfigurationError
from revarq.domain.models.member import Member
from revarq.factories.container import Container, ContainerOverrides
from tests.fakes.app_config_builders import build_app_config
from tests.fakes.fake_clock import FakeClock


def _container(tmp_path: Path, tokens: str | None, **run: Any) -> Container:
    config = build_app_config(tmp_path, Member.P5, "csv")
    config = replace(config, run=replace(config.run, **run))
    environ = {} if tokens is None else {"GITHUB_TOKENS": tokens}
    return Container(config, environ, ContainerOverrides(clock=FakeClock()))


def test_automatic_jobs_is_one_dedicated_thread_per_token(tmp_path: Path) -> None:
    assert _container(tmp_path, "a,b,c", threads_per_token=1).auto_jobs() == 3
    assert _container(tmp_path, "a,b,c").auto_jobs() == 6  # padrão: 2 por token


def test_automatic_jobs_without_tokens_is_only_the_local_work(tmp_path: Path) -> None:
    container = _container(tmp_path, None, local_workers=3)

    assert container.auto_jobs() == 3


def test_automatic_jobs_never_exceeds_the_limit(tmp_path: Path) -> None:
    tokens = ",".join(f"t{i}" for i in range(40))

    assert _container(tmp_path, tokens).auto_jobs() == 32


def test_local_workers_default_leaves_two_cores_free_and_stays_between_one_and_four(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    container = _container(tmp_path, "a")
    for cores, expected in ((1, 1), (2, 1), (4, 2), (6, 4), (64, 4)):
        monkeypatch.setattr("os.cpu_count", lambda cores=cores: cores)
        assert container.local_workers == expected


def test_the_run_section_accepts_zero_but_not_other_out_of_range_values() -> None:
    RunConfig(Member.P1, Path("d"), 42, jobs=AUTO, local_workers=AUTO)
    with pytest.raises(ConfigurationError):
        RunConfig(Member.P1, Path("d"), 42, jobs=33)
    with pytest.raises(ConfigurationError):
        RunConfig(Member.P1, Path("d"), 42, local_workers=-1)


def test_tokens_whose_accounts_cannot_be_identified_stop_the_run_instead_of_splitting_the_quota(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    container = _container(tmp_path, "a,b")
    failing = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(502)))
    monkeypatch.setattr(container, "_open_http", lambda: failing)

    with pytest.raises(ConfigurationError, match="which account each token belongs to"):
        container._token_accounts(("a", "b"))
