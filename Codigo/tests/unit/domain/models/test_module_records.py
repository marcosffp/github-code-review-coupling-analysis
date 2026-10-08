from typing import Any

import pytest

from revarq.domain.errors import ContractViolation
from tests.fakes.module_builders import module_row, module_summary


def test_a_valid_module_row_is_accepted() -> None:
    assert module_row().module == "core"


@pytest.mark.parametrize(
    "overrides",
    [{"module": " "}, {"root": "/abs"}, {"root": "."}, {"file_count": -1}],
)
def test_invalid_module_rows_are_refused(overrides: dict[str, Any]) -> None:
    with pytest.raises(ContractViolation):
        module_row(**overrides)


def test_a_valid_summary_is_accepted() -> None:
    assert module_summary().largest_share == 0.6


@pytest.mark.parametrize(
    "overrides",
    [
        {"window": 0},
        {"module_count": -1},
        {"production_files": -1},
        {"unowned_files": -1},
        {"unowned_files": 6},
        {"largest_share": 1.5},
        {"largest_share": -0.1},
    ],
)
def test_invalid_summaries_are_refused(overrides: dict[str, Any]) -> None:
    with pytest.raises(ContractViolation):
        module_summary(**overrides)


def test_the_share_may_be_missing_when_there_are_no_files() -> None:
    summary = module_summary(production_files=0, module_count=0, largest_share=None)

    assert summary.largest_share is None
