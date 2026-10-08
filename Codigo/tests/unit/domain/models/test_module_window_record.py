from typing import Any

import pytest

from revarq.domain.errors import ContractViolation
from tests.fakes.module_window_builders import module_window_row

_FIRST: dict[str, Any] = {
    "previous_window": None,
    "previous_boundary": None,
    "relative_growth": None,
    "absolute_growth": None,
    "growth_per_30_days": None,
}


def test_a_coherent_row_is_accepted() -> None:
    assert module_window_row().boundary == 3


def test_the_first_window_has_no_previous_values() -> None:
    assert module_window_row(**_FIRST).absolute_growth is None


def test_a_previous_b_of_zero_leaves_the_relative_growth_empty() -> None:
    row = module_window_row(previous_boundary=0, absolute_growth=3, relative_growth=None)

    assert row.relative_growth is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"window": 0, "previous_window": None},
        {"previous_window": 24},
        {"module": " "},
        {"boundary": -1, "absolute_growth": -3},
        {"previous_boundary": None},
        {"absolute_growth": None},
        {"growth_per_30_days": None},
        {"absolute_growth": 5},
        {"relative_growth": None},
        {"previous_boundary": 0, "absolute_growth": 3},
        {**_FIRST, "relative_growth": 0.5},
        {"prs_touching": 3},
        {"prs_ok_in_window": 4},
        {"relative_growth": float("inf")},
    ],
)
def test_incoherent_rows_are_rejected(overrides: dict[str, Any]) -> None:
    with pytest.raises(ContractViolation):
        module_window_row(**overrides)
