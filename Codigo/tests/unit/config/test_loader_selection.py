from datetime import date
from pathlib import Path

import pytest

from revarq.config.loader import load_config
from revarq.config.preflight_config import PreflightConfig
from revarq.config.selection_config import SelectionConfig, SelectionMode
from revarq.domain.criteria.structure_thresholds import StructureThresholds
from revarq.domain.errors import ConfigurationError
from revarq.domain.funnel.thresholds import FunnelV13Thresholds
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


def test_the_walk_batch_floor_is_read_from_the_selection_section(tmp_path: Path) -> None:
    assert load_config(_write(tmp_path)).selection.walk_batch_floor == 1
    assert load_config(_write(tmp_path, "walk_batch_floor = 100")).selection.walk_batch_floor == 100


def test_selection_defaults_follow_the_protocol(tmp_path: Path) -> None:
    selection = load_config(_write(tmp_path)).selection

    assert selection.mode is None
    assert selection.target_approved == 1000
    assert selection.list_min_stars == 50
    assert selection.list_max_stars is None
    assert selection.split == "round_robin"
    assert selection.list_dates == ()
    assert selection.excluded_repos_file is None
    assert selection.thresholds == FunnelV13Thresholds()
    assert selection.structure == StructureThresholds()
    assert selection.pilot_prs == 20


def test_selection_protocol_keys_are_loaded(tmp_path: Path) -> None:
    extra = (
        'mode = "pilot"\ntarget_approved = 5\n'
        "list_max_stars = 49\n"
        'list_dates = ["2026-01-02", "2026-03-04"]\n'
        'excluded_repos_file = "../Artefatos/x.csv"\n'
        "min_merged_prs = 25\nmin_parsed_ratio = 0.8\npushed_since = 2023-08-01\nmin_age_years = 3"
    )

    selection = load_config(_write(tmp_path, extra)).selection

    assert selection.mode is SelectionMode.PILOT
    assert selection.target_approved == 5
    assert selection.list_max_stars == 49
    assert selection.list_dates == (date(2026, 1, 2), date(2026, 3, 4))
    assert selection.excluded_repos_file == (tmp_path / "Artefatos" / "x.csv").resolve()
    assert selection.thresholds.min_merged_prs == 25
    assert selection.thresholds.min_parsed_ratio == 0.8
    assert selection.thresholds.pushed_since == date(2023, 8, 1)
    assert selection.thresholds.min_age_years == 3


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ('mode = "other"', r"selection\.mode"),
        ('split = "random"', r"selection\.split"),
        ('split = "hash"', r"selection\.partition_salt"),
        ("min_parsed_ratio = 2.0", r"selection: min_parsed_ratio"),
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
    ],
)
def test_invalid_structure_keys_name_the_key(tmp_path: Path, line: str, message: str) -> None:
    with pytest.raises(ConfigurationError, match=message):
        load_config(_write(tmp_path, line))


def test_preflight_section_is_optional_and_loaded(tmp_path: Path) -> None:
    assert load_config(_write(tmp_path)).preflight == PreflightConfig()
    text = EXAMPLE_CONFIG.read_text(encoding="utf-8") + (
        '\n[preflight]\nmin_cpu_count = 8\nmin_free_disk_gb = 50\nsmoke_repo = "acme__tiny"\n'
        'accounts_registry = "contas.csv"\nexpected_config_hash = "abc"\n'
    )
    path = tmp_path / "other.toml"
    path.write_text(text, encoding="utf-8")

    preflight = load_config(path).preflight

    assert (preflight.min_cpu_count, preflight.min_free_disk_gb) == (8, 50.0)
    assert preflight.smoke_repo == "acme__tiny"
    assert preflight.expected_config_hash == "abc"
    assert preflight.expected_bots_hash is None
    assert preflight.accounts_registry == (tmp_path / "contas.csv").resolve()


def test_hash_split_reads_the_partition_salt(tmp_path: Path) -> None:
    selection = load_config(_write(tmp_path, 'split = "hash"\npartition_salt = "abc"')).selection

    assert (selection.split, selection.partition_salt) == ("hash", "abc")
