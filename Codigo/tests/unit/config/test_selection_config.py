import pytest

from revarq.config.selection_config import SelectionConfig
from revarq.domain.errors import ConfigurationError
from tests.fakes.selection_config_builders import build_selection_config

_COUNT_FIELDS = [
    "search_limit",
    "starters_per_language",
    "reserves_per_language",
    "releases_per_repo",
    "delta_sample_size",
]


def test_the_walk_batch_floor_defaults_to_one_and_must_be_positive() -> None:
    assert SelectionConfig().walk_batch_floor == 1
    for value in (0, -1):
        with pytest.raises(ConfigurationError, match="walk_batch_floor"):
            SelectionConfig(walk_batch_floor=value)


def test_defaults_match_the_pilot_plan() -> None:
    config = SelectionConfig()

    assert config.search_limit == 1000
    assert (config.starters_per_language, config.reserves_per_language) == (20, 4)
    assert (config.releases_per_repo, config.delta_sample_size) == (6, 3)


@pytest.mark.parametrize("field", _COUNT_FIELDS)
@pytest.mark.parametrize("value", [0, -1])
def test_counts_below_one_are_reported(field: str, value: int) -> None:
    with pytest.raises(ConfigurationError, match=rf"selection\.{field}"):
        build_selection_config(**{field: value})


@pytest.mark.parametrize("field", _COUNT_FIELDS)
def test_bool_is_not_an_integer(field: str) -> None:
    with pytest.raises(ConfigurationError, match=rf"selection\.{field}"):
        build_selection_config(**{field: True})


def test_search_limit_is_capped_at_one_thousand() -> None:
    with pytest.raises(ConfigurationError, match=r"selection\.search_limit"):
        build_selection_config(search_limit=1001)


def test_starters_must_be_even() -> None:
    with pytest.raises(ConfigurationError, match=r"selection\.starters_per_language"):
        build_selection_config(starters_per_language=3)


def test_releases_need_at_least_two() -> None:
    with pytest.raises(ConfigurationError, match=r"selection\.releases_per_repo"):
        build_selection_config(releases_per_repo=1)


def test_starters_and_reserves_must_fit_in_the_search() -> None:
    with pytest.raises(ConfigurationError, match=r"selection\.reserves_per_language"):
        build_selection_config(search_limit=20, starters_per_language=20, reserves_per_language=4)


def test_min_stars_is_not_a_selection_key() -> None:
    assert not hasattr(SelectionConfig(), "min_stars")
