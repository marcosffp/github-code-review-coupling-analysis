import re
from collections.abc import Collection
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from revarq.config.loader import load_config
from revarq.config.preflight_config import PreflightConfig
from revarq.domain.errors import ConfigurationError
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.factories.container import ContainerOverrides
from revarq.factories.preflight_smoke import ContainerSmokeTest
from tests.fakes.app_config_builders import EXAMPLE_CONFIG
from tests.fakes.builders import pull_request


class _Info:
    def metadata(self, repo: RepoId) -> RepositoryMetadata:
        return RepositoryMetadata(repo, "Python", 10, 0, datetime(2026, 9, 1, tzinfo=UTC), "main")

    def merged_pull_request_count(self, repo: RepoId, since: datetime) -> int:
        return 0


class _PullRequests:
    def __init__(self, count: int) -> None:
        self._count = count

    def merged_between(
        self,
        repo: RepoId,
        base_branch: str,
        start: datetime,
        end: datetime,
        *,
        known: Collection[int] = (),
    ) -> tuple[PullRequest, ...]:
        return tuple(pull_request(number=n) for n in range(1, self._count + 1))


def _config(tmp_path: Path, repo: str | None = "acme__tiny"):  # type: ignore[no-untyped-def]
    text = EXAMPLE_CONFIG.read_text(encoding="utf-8")
    text = re.sub(r'^data_dir = "[^"]*"', 'data_dir = "data"', text, flags=re.MULTILINE)
    path = tmp_path / "revarq.toml"
    path.write_text(text, encoding="utf-8")
    config = load_config(path)
    return replace(config, preflight=PreflightConfig(smoke_repo=repo))


def _smoke(tmp_path: Path, count: int, repo: str | None = "acme__tiny") -> ContainerSmokeTest:
    overrides = ContainerOverrides(info=_Info(), pull_requests=_PullRequests(count))
    return ContainerSmokeTest(_config(tmp_path, repo), {}, overrides)


def test_the_smoke_persists_the_real_pull_requests_in_a_temporary_directory(
    tmp_path: Path,
) -> None:
    result = _smoke(tmp_path, 4).run()

    assert (result.persisted, result.discarded) == (4, 0)
    assert not (tmp_path / "data").exists()  # nada entra no conjunto de dados


def test_a_repository_without_merged_pull_requests_persists_nothing(tmp_path: Path) -> None:
    assert _smoke(tmp_path, 0).run().persisted == 0


def test_the_smoke_needs_a_configured_repository(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="smoke_repo"):
        _smoke(tmp_path, 1, repo=None).run()
