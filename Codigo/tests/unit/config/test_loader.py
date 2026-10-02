from pathlib import Path

import pytest

from revarq.config.app_config import AppConfig, RunConfig, StorageConfig
from revarq.config.loader import load_config
from revarq.domain.errors import ConfigurationError
from revarq.domain.models.member import Member
from tests.fakes.github_config_builders import build_github_config, with_github_section

_BASE = """
[run]
member = "P3"
data_dir = "../dados"
seed = 42

[storage]
adapter = "csv"
"""
_VALID = with_github_section(_BASE)


def _write(tmp_path: Path, content: str) -> Path:
    config_dir = tmp_path / "Codigo"
    config_dir.mkdir()
    path = config_dir / "revarq.toml"
    path.write_text(content, encoding="utf-8")
    return path


def test_loads_all_sections(tmp_path: Path) -> None:
    config = load_config(_write(tmp_path, _VALID))

    assert config == AppConfig(
        run=RunConfig(member=Member.P3, data_dir=(tmp_path / "dados").resolve(), seed=42),
        storage=StorageConfig(adapter="csv"),
        github=build_github_config(),
    )


def test_data_dir_is_relative_to_config_file(tmp_path: Path) -> None:
    config = load_config(_write(tmp_path, _VALID))

    assert config.run.data_dir.is_absolute()
    assert config.run.data_dir.name == "dados"


def test_invalid_member_is_reported(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match=r"run\.member"):
        load_config(_write(tmp_path, _VALID.replace('"P3"', '"P7"')))


def test_missing_storage_section_is_reported(tmp_path: Path) -> None:
    content = _VALID.replace("[storage]", "[other]")

    with pytest.raises(ConfigurationError, match="storage"):
        load_config(_write(tmp_path, content))


def test_missing_github_section_is_reported(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match=r"missing configuration key: github"):
        load_config(_write(tmp_path, _BASE))


def test_invalid_strategy_names_the_key(tmp_path: Path) -> None:
    content = _VALID.replace('releases = "graphql"', 'releases = "soap"')

    with pytest.raises(ConfigurationError, match=r"github\.strategies\.releases"):
        load_config(_write(tmp_path, content))


def test_missing_manifest_language_names_the_key(tmp_path: Path) -> None:
    content = _VALID.replace('python = ["pyproject.toml", "setup.py", "setup.cfg"]', "")

    with pytest.raises(ConfigurationError, match=r"github\.manifest_files\.python"):
        load_config(_write(tmp_path, content))


def test_out_of_range_github_value_is_reported(tmp_path: Path) -> None:
    content = _VALID.replace("pull_request_page_size = 25", "pull_request_page_size = 500")

    with pytest.raises(ConfigurationError, match=r"github\.pull_request_page_size"):
        load_config(_write(tmp_path, content))


def test_timeout_accepts_fractional_seconds(tmp_path: Path) -> None:
    content = _VALID.replace("timeout_seconds = 30", "timeout_seconds = 2.5")

    assert load_config(_write(tmp_path, content)).github.timeout_seconds == 2.5
