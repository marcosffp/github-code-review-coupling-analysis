from datetime import date
from pathlib import Path

import pytest

from revarq.config.loader import load_config
from revarq.config.selection_config import SelectionConfig, SelectionMode
from revarq.domain.criteria.funnel_thresholds import FunnelThresholds
from revarq.domain.criteria.structure_thresholds import StructureThresholds
from revarq.domain.errors import ConfigurationError
from tests.fakes.app_config_builders import EXAMPLE_CONFIG


def _write(tmp_path: Path, extra: str = "") -> Path:
    text = EXAMPLE_CONFIG.read_text(encoding="utf-8")
    if extra:
        text = text.replace("delta_sample_size = 3", f"delta_sample_size = 3\n{extra}", 1)
    config_dir = tmp_path / "Codigo"
    config_dir.mkdir(exist_ok=True)
    path = config_dir / "revarq.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_selection_defaults_follow_the_protocol(tmp_path: Path) -> None:
    selection = load_config(_write(tmp_path)).selection

    assert selection.mode is None
    assert selection.target_per_language == 25
    assert selection.split == "round_robin"
    assert selection.list_dates == ()
    assert selection.excluded_repos_file is None
    assert selection.thresholds == FunnelThresholds()
    assert selection.structure == StructureThresholds()
    assert selection.pilot_prs == 20
    assert (selection.batch_factor, selection.prefilter_batch) == (4, 20)
    assert selection.measures_cache is True


def test_selection_protocol_keys_are_loaded(tmp_path: Path) -> None:
    extra = (
        'mode = "pilot"\ntarget_per_language = 5\n'
        'list_dates = ["2026-01-02", "2026-03-04"]\n'
        'excluded_repos_file = "../Artefatos/x.csv"\n'
        'min_window_prs = 500\nmax_bot_ratio = 0.3\nexcluded_words = ["foo"]'
    )

    selection = load_config(_write(tmp_path, extra)).selection

    assert selection.mode is SelectionMode.PILOT
    assert selection.target_per_language == 5
    assert selection.list_dates == (date(2026, 1, 2), date(2026, 3, 4))
    assert selection.excluded_repos_file == (tmp_path / "Artefatos" / "x.csv").resolve()
    assert selection.thresholds.min_window_prs == 500
    assert selection.thresholds.max_bot_ratio == 0.3
    assert selection.thresholds.excluded_words == ("foo",)


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ('mode = "other"', r"selection\.mode"),
        ('split = "random"', r"selection\.split"),
        ("max_bot_ratio = 2.0", r"selection: max_bot_ratio"),
        ('list_dates = ["2026-03-04", "2026-01-02"]', r"selection\.list_dates"),
        ('list_dates = ["nope"]', r"selection\.list_dates"),
    ],
)
def test_invalid_protocol_selection_keys_name_the_key(
    tmp_path: Path, line: str, message: str
) -> None:
    with pytest.raises(ConfigurationError, match=message):
        load_config(_write(tmp_path, line))


def test_resolved_mode_depends_on_the_study_section() -> None:
    selection = SelectionConfig()

    assert selection.resolved_mode(study_configured=True) is SelectionMode.PROTOCOL
    assert selection.resolved_mode(study_configured=False) is SelectionMode.PILOT
    pinned = SelectionConfig(mode=SelectionMode.PILOT)
    assert pinned.resolved_mode(study_configured=True) is SelectionMode.PILOT


def test_structure_thresholds_and_pilot_size_are_loaded(tmp_path: Path) -> None:
    extra = (
        "min_modules = 5\nmax_modules = 40\nmax_module_share = 0.5\n"
        "max_extraction_seconds = 90\npilot_prs = 10"
    )

    selection = load_config(_write(tmp_path, extra)).selection

    assert selection.structure.min_modules == 5
    assert selection.structure.max_modules == 40
    assert selection.structure.max_module_share == 0.5
    assert selection.structure.max_extraction_seconds == 90.0
    assert selection.structure.min_retained_share == StructureThresholds().min_retained_share
    assert selection.pilot_prs == 10


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("max_module_share = 1.5", r"selection: max_module_share"),
        ("min_modules = 70", r"selection: min_modules"),
        ("pilot_prs = 0", r"selection\.pilot_prs"),
        ("batch_factor = 0", r"selection\.batch_factor"),
        ("prefilter_batch = 0", r"selection\.prefilter_batch"),
    ],
)
def test_invalid_structure_keys_name_the_key(tmp_path: Path, line: str, message: str) -> None:
    with pytest.raises(ConfigurationError, match=message):
        load_config(_write(tmp_path, line))


def test_the_performance_keys_are_loaded(tmp_path: Path) -> None:
    extra = "batch_factor = 2\nprefilter_batch = 5\nmeasures_cache = false"

    selection = load_config(_write(tmp_path, extra)).selection

    assert (selection.batch_factor, selection.prefilter_batch) == (2, 5)
    assert selection.measures_cache is False
