from typing import Any

import pytest

from revarq.application.analysis.growth_units import (
    GrowthUnit,
    eligible_units,
    lagged_units,
    sixty_day_units,
    without_largest_growths,
)
from revarq.domain.models.language import Language
from revarq.domain.models.module_window_sar_record import ModuleWindowSarRecord
from tests.fakes.sar_builders import module_window_sar_row


def _row(window: int, module: str = "m", **overrides: Any) -> ModuleWindowSarRecord:
    return module_window_sar_row(module, window, "o/r", **overrides)


def test_units_with_fewer_prs_than_the_minimum_are_excluded() -> None:
    rows = [
        _row(2, prs_count=2, shrunk_sar=0.5, relative_growth=0.1),
        _row(3, prs_count=3, mean_sar=0.4, shrunk_sar=0.5, relative_growth=0.2),
        _row(4, prs_count=7, mean_sar=0.4, shrunk_sar=0.6, relative_growth=0.3),
    ]

    assert [u.window for u in eligible_units(rows, 3)] == [3, 4]
    assert [u.window for u in eligible_units(rows, 2)] == [2, 3, 4]
    assert [u.window for u in eligible_units(rows, 5)] == [4]


def test_units_without_a_shrunk_sar_or_a_growth_are_excluded() -> None:
    rows = [
        _row(2, prs_count=5, mean_sar=0.4, shrunk_sar=None),
        _row(3, prs_count=5, mean_sar=0.4, shrunk_sar=0.4, relative_growth=None),
        _row(4, prs_count=5, mean_sar=0.4, shrunk_sar=0.4, relative_growth=0.0),
    ]

    assert [(u.window, u.sar, u.growth) for u in eligible_units(rows, 3)] == [(4, 0.4, 0.0)]


def test_lagged_units_pair_the_growth_with_the_previous_windows_sar() -> None:
    rows = [
        _row(2, prs_count=4, mean_sar=0.3, shrunk_sar=0.3, relative_growth=0.9),
        _row(3, prs_count=4, mean_sar=0.7, shrunk_sar=0.7, relative_growth=0.5),
        _row(4, prs_count=1, mean_sar=0.2, shrunk_sar=0.2, relative_growth=0.1),
        _row(5, prs_count=4, mean_sar=0.9, shrunk_sar=0.9, relative_growth=0.4),
    ]

    assert [(u.window, u.sar, u.growth, u.n_prs) for u in lagged_units(rows, 3)] == [
        (3, 0.3, 0.5, 4),  # SAR da janela 2 explica o crescimento da 3
        (4, 0.7, 0.1, 4),
    ]  # a janela 5 não entra: a 4 tem só 1 PR


def test_lagged_units_need_the_previous_window_to_exist_for_the_same_module() -> None:
    rows = [
        _row(2, "a", prs_count=4, mean_sar=0.3, shrunk_sar=0.3, relative_growth=0.9),
        _row(3, "b", prs_count=4, mean_sar=0.7, shrunk_sar=0.7, relative_growth=0.5),
    ]

    assert lagged_units(rows, 3) == []


def test_sixty_day_units_aggregate_pairs_of_windows() -> None:
    rows = [
        _row(1, prs_count=2, mean_sar=0.2, shrunk_sar=0.2, boundary=4, relative_growth=None),
        _row(2, prs_count=3, mean_sar=0.6, shrunk_sar=0.6, boundary=5, relative_growth=0.25),
        _row(3, prs_count=1, mean_sar=0.0, shrunk_sar=0.0, boundary=6, relative_growth=0.2),
        _row(4, prs_count=2, mean_sar=0.5, shrunk_sar=0.5, boundary=10, relative_growth=0.5),
    ]

    (unit,) = sixty_day_units(rows, 3)

    assert unit.window == 2  # segunda janela de 60 dias (janelas 3 e 4)
    assert unit.n_prs == 3
    assert unit.sar == pytest.approx((1 * 0.0 + 2 * 0.5) / 3)  # ponderado por n_prs
    assert unit.growth == pytest.approx((10 - 5) / 5)  # b[4] contra b[2]


def test_sixty_day_units_skip_a_zero_previous_boundary_and_a_small_total() -> None:
    zero_base = [
        _row(2, prs_count=3, mean_sar=0.6, shrunk_sar=0.6, boundary=0, relative_growth=None),
        _row(4, prs_count=3, mean_sar=0.5, shrunk_sar=0.5, boundary=10, relative_growth=0.5),
    ]
    small = [
        _row(2, prs_count=3, mean_sar=0.6, shrunk_sar=0.6, boundary=5, relative_growth=0.25),
        _row(4, prs_count=2, mean_sar=0.5, shrunk_sar=0.5, boundary=10, relative_growth=0.5),
    ]

    assert sixty_day_units(zero_base, 3) == []
    assert sixty_day_units(small, 3) == []
    assert len(sixty_day_units(small, 2)) == 1


def _unit(window: int, growth: float, module: str = "m") -> GrowthUnit:
    return GrowthUnit("o__r", module, window, Language.PYTHON, 5, 0.5, growth)


def test_without_the_largest_growths_drops_the_top_values() -> None:
    units = [_unit(1, 0.1), _unit(2, 9.0), _unit(3, 0.3), _unit(4, 5.0), _unit(5, 7.0)]

    assert [u.window for u in without_largest_growths(units, 3)] == [1, 3]
    assert without_largest_growths(units, 0) == units
    assert without_largest_growths([], 3) == []
