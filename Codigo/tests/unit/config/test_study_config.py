from datetime import date

import pytest

from revarq.config.study_config import StudyConfig
from revarq.domain.errors import ConfigurationError
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from revarq.domain.study.calendar import STUDY_CALENDAR
from tests.fakes.study_config_builders import build_study_config


def test_defaults_follow_the_protocol() -> None:
    config = StudyConfig()

    assert config.window_end is None
    assert (config.window_days, config.window_count) == (30, 24)
    assert config.unresolved_ratio_max == 0.3
    assert config.diff_local_gate_prs == 100
    assert config.diff_local_min_agreement == 0.95
    assert config.large_pr_files == 100


def test_grid_uses_the_configured_values() -> None:
    config = build_study_config(window_days=60, window_count=12)

    assert config.grid() == FixedWindowGrid(date(2024, 12, 31), 60, 12)


def test_grid_without_window_end_names_the_key() -> None:
    with pytest.raises(ConfigurationError, match=r"study\.window_end is required"):
        StudyConfig().grid()


@pytest.mark.parametrize("field", ["window_days", "window_count", "diff_local_gate_prs"])
@pytest.mark.parametrize("value", [0, -1])
def test_counts_below_one_are_reported(field: str, value: int) -> None:
    with pytest.raises(ConfigurationError, match=rf"study\.{field} must be at least 1"):
        build_study_config(**{field: value})


@pytest.mark.parametrize(
    "field", ["window_days", "window_count", "diff_local_gate_prs", "large_pr_files"]
)
def test_bool_is_not_an_integer(field: str) -> None:
    with pytest.raises(ConfigurationError, match=rf"study\.{field} must be an integer"):
        build_study_config(**{field: True})


def test_large_pr_files_below_one_is_reported() -> None:
    with pytest.raises(ConfigurationError, match=r"study\.large_pr_files"):
        build_study_config(large_pr_files=0)


@pytest.mark.parametrize("value", [-0.1, float("inf"), float("nan")])
def test_unresolved_ratio_must_be_a_non_negative_finite_number(value: float) -> None:
    with pytest.raises(ConfigurationError, match=r"study\.unresolved_ratio_max"):
        build_study_config(unresolved_ratio_max=value)


def test_unresolved_ratio_above_one_is_allowed() -> None:
    assert build_study_config(unresolved_ratio_max=2.0).unresolved_ratio_max == 2.0


@pytest.mark.parametrize("value", [0.0, -0.5, 1.01, float("nan")])
def test_agreement_must_be_in_the_half_open_unit_interval(value: float) -> None:
    with pytest.raises(ConfigurationError, match=r"study\.diff_local_min_agreement"):
        build_study_config(diff_local_min_agreement=value)


def test_agreement_of_one_is_allowed() -> None:
    assert build_study_config(diff_local_min_agreement=1.0).diff_local_min_agreement == 1.0


def test_configured_grid_is_none_without_window_end_and_the_grid_with_it() -> None:
    assert StudyConfig().configured_grid() is None
    assert build_study_config().configured_grid() == build_study_config().grid()


def test_the_collection_windows_follow_the_snapshot_grid_mode() -> None:
    assert StudyConfig().collection_windows() is None
    assert build_study_config().collection_windows() == build_study_config().grid()
    calendar = build_study_config(snapshot_grid="calendar", window_end=STUDY_CALENDAR.last_day)
    assert calendar.collection_windows() is STUDY_CALENDAR


def test_the_calendar_grid_refuses_a_window_end_that_disagrees_with_the_study_period() -> None:
    with pytest.raises(ConfigurationError, match="disagrees with the study calendar"):
        build_study_config(snapshot_grid="calendar", window_end=date(2024, 12, 31))
