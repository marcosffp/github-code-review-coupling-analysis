from dataclasses import fields
from pathlib import Path

import pytest

from revarq.config.loader import load_config
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.errors import ConfigurationError
from tests.fakes.bots_config_builders import with_bots_section
from tests.fakes.criteria_config_builders import CRITERIA_TOML, build_acceptance_thresholds
from tests.fakes.extractors_config_builders import with_extractors_section
from tests.fakes.github_config_builders import with_github_section
from tests.fakes.selection_config_builders import with_selection_section

_BASE = """
[run]
member = "P1"
data_dir = "../dados"
seed = 42

[storage]
adapter = "csv"
"""
_WITHOUT_CRITERIA = with_bots_section(
    with_selection_section(with_extractors_section(with_github_section(_BASE)))
)
_VALID = _WITHOUT_CRITERIA + CRITERIA_TOML


def _load(tmp_path: Path, content: str) -> AcceptanceThresholds:
    path = tmp_path / "revarq.toml"
    path.write_text(content, encoding="utf-8")
    return load_config(path).criteria


def test_loads_one_key_per_threshold(tmp_path: Path) -> None:
    content = _VALID.replace("min_modules = 5", "min_modules = 8").replace(
        "max_bot_ratio = 0.5", "max_bot_ratio = 0.25"
    )

    assert _load(tmp_path, content) == build_acceptance_thresholds(
        min_modules=8, max_bot_ratio=0.25
    )


def test_defaults_are_the_documented_ones(tmp_path: Path) -> None:
    assert _load(tmp_path, _VALID) == AcceptanceThresholds()


def test_every_threshold_has_a_key() -> None:
    names = {field.name for field in fields(AcceptanceThresholds)}

    assert all(f"{name} =" in CRITERIA_TOML for name in names)


def test_missing_section_is_reported(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match=r"missing configuration key: criteria"):
        _load(tmp_path, _WITHOUT_CRITERIA)


def test_missing_key_names_the_key(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match=r"criteria\.min_modules"):
        _load(tmp_path, _VALID.replace("min_modules = 5", ""))


@pytest.mark.parametrize(
    ("old", "new", "key"),
    [
        ("min_reviewed_ratio = 0.5", "min_reviewed_ratio = 1.5", "min_reviewed_ratio"),
        ("min_reviewed_ratio = 0.5", "min_reviewed_ratio = nan", "min_reviewed_ratio"),
        ("max_bot_ratio = 0.5", "max_bot_ratio = inf", "max_bot_ratio"),
        ("max_bot_ratio = 0.5", "max_bot_ratio = 0", "max_bot_ratio"),
        ("window_count = 5", "window_count = 0", "window_count"),
        ("active_months = 6", "active_months = 0", "active_months"),
        ("min_modules = 5", "min_modules = -1", "min_modules"),
        ("min_stars = 1000", "min_stars = true", "min_stars"),
        ("min_modules = 5", "min_modules = 5.5", "min_modules"),
        ("min_modules = 5", 'min_modules = "5"', "min_modules"),
        ("max_bot_ratio = 0.5", "max_bot_ratio = false", "max_bot_ratio"),
    ],
)
def test_invalid_value_names_the_key(tmp_path: Path, old: str, new: str, key: str) -> None:
    with pytest.raises(ConfigurationError, match=rf"criteria\.{key}"):
        _load(tmp_path, _WITHOUT_CRITERIA + CRITERIA_TOML.replace(old, new))


def test_ratio_accepts_an_integer_value(tmp_path: Path) -> None:
    content = _VALID.replace("min_reviewed_ratio = 0.5", "min_reviewed_ratio = 1")

    assert _load(tmp_path, content).min_reviewed_ratio == 1.0
