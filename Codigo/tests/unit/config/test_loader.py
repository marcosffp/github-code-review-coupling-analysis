from pathlib import Path

import pytest

from revarq.config.app_config import AppConfig, RunConfig, StorageConfig
from revarq.config.loader import load_config
from revarq.domain.errors import ConfigurationError
from revarq.domain.models.member import Member

_VALID = """
[run]
member = "P3"
data_dir = "../dados"
seed = 42

[storage]
adapter = "csv"
"""


def _write(tmp_path: Path, content: str) -> Path:
    config_dir = tmp_path / "Codigo"
    config_dir.mkdir()
    path = config_dir / "revarq.toml"
    path.write_text(content, encoding="utf-8")
    return path


def test_loads_run_and_storage_sections(tmp_path: Path) -> None:
    config = load_config(_write(tmp_path, _VALID))

    assert config == AppConfig(
        run=RunConfig(member=Member.P3, data_dir=(tmp_path / "dados").resolve(), seed=42),
        storage=StorageConfig(adapter="csv"),
    )


def test_data_dir_is_relative_to_config_file(tmp_path: Path) -> None:
    config = load_config(_write(tmp_path, _VALID))

    assert config.run.data_dir.is_absolute()
    assert config.run.data_dir.name == "dados"


def test_invalid_member_is_reported(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match=r"run\.member"):
        load_config(_write(tmp_path, _VALID.replace('"P3"', '"P7"')))


def test_missing_storage_section_is_reported(tmp_path: Path) -> None:
    content = _VALID.split("[storage]", maxsplit=1)[0]

    with pytest.raises(ConfigurationError, match="storage"):
        load_config(_write(tmp_path, content))
