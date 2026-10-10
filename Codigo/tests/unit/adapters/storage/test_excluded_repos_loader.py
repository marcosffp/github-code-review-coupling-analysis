from pathlib import Path

import pytest

from revarq.adapters.storage.excluded_repos_loader import load_excluded_repos
from revarq.domain.errors import ConfigurationError
from revarq.domain.models.repo_id import RepoId

_REPO_ROOT_FILE = Path(__file__).resolve().parents[5] / "Artefatos" / "repos_antigos.csv"


def test_no_file_excludes_nothing() -> None:
    assert load_excluded_repos(None) == frozenset()


def test_reads_the_repo_id_column(tmp_path: Path) -> None:
    path = tmp_path / "old.csv"
    path.write_text("repo_id\nacme__widgets\n psf__requests \n", encoding="utf-8")

    assert load_excluded_repos(path) == {RepoId("acme", "widgets"), RepoId("psf", "requests")}


def test_a_missing_file_is_a_configuration_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="cannot be read"):
        load_excluded_repos(tmp_path / "absent.csv")


def test_a_missing_column_is_a_configuration_error(tmp_path: Path) -> None:
    path = tmp_path / "old.csv"
    path.write_text("name\nx\n", encoding="utf-8")

    with pytest.raises(ConfigurationError, match="missing column"):
        load_excluded_repos(path)


def test_an_invalid_identifier_is_a_configuration_error(tmp_path: Path) -> None:
    path = tmp_path / "old.csv"
    path.write_text("repo_id\nnot-an-id\n", encoding="utf-8")

    with pytest.raises(ConfigurationError):
        load_excluded_repos(path)


def test_the_artifact_lists_the_forty_six_pilot_repositories() -> None:
    assert len(load_excluded_repos(_REPO_ROOT_FILE)) == 46
