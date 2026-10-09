import math

import pytest

from revarq.adapters.analysis.analysis_statistics import AnalysisStatistics
from revarq.application.analysis.context import AnalysisContext
from revarq.application.analysis.power_report import (
    Effect,
    PowerCase,
    power_row,
    reliability_report,
    standardized_effect,
)
from revarq.application.analysis.units import Unit, units_of
from revarq.domain.inference.analysis_settings import AnalysisSettings
from revarq.domain.inference.resampling import Reliability
from revarq.domain.models.language import Language
from tests.fakes.pr_edge_builders import pr_edge_row
from tests.fakes.sar_builders import sar_row

_Z80 = 1.959964 + 0.841621
_CONTEXT = AnalysisContext(AnalysisStatistics(), AnalysisSettings(), 42)


def _case(sizes: tuple[int, ...], effect: Effect | None, reliability: float | None) -> PowerCase:
    rel = Reliability(
        "ok" if reliability is not None else "insufficient_units", None, reliability, 9, 3
    )
    return PowerCase("rq3", "teste", "ok", sizes, effect, rel)


def test_kish_and_conservative_sizes_use_the_cluster_sizes() -> None:
    row = power_row(_CONTEXT, _case((20, 20, 40, 40, 80), None, None))

    assert row[3:7] == [200, 5, pytest.approx(200**2 / 10400), 5]
    assert row[7] == pytest.approx(math.tanh(_Z80 / math.sqrt(200**2 / 10400 - 3)), abs=1e-4)
    assert row[9] == pytest.approx(math.tanh(_Z80 / math.sqrt(5 - 3)), abs=1e-4)


def test_with_too_few_clusters_the_minimum_detectable_rho_is_undefined() -> None:
    row = power_row(_CONTEXT, _case((50, 50, 50), None, None))

    assert row[9] is None
    assert row[12] == "indeterminado"


def test_the_target_gate_marks_ok_only_at_or_below_the_cutoff() -> None:
    many = power_row(_CONTEXT, _case(tuple([40] * 400), None, None))
    few = power_row(_CONTEXT, _case(tuple([40] * 20), None, None))

    assert many[12] == "ok"
    assert few[12] == "acima do corte"


def test_the_construct_scale_and_the_moderate_effect_check() -> None:
    effect = Effect(0.05, -0.05, 0.15)

    row = power_row(_CONTEXT, _case(tuple([30] * 50), effect, 0.25))

    assert row[16] == 0.25
    assert row[17:20] == [pytest.approx(0.1), pytest.approx(-0.1), pytest.approx(0.3)]
    assert row[20] == "sim"  # o IC observado cabe em (-0,30; 0,30)
    assert row[21] == "nao"  # no construto o limite superior chega a 0,30


def test_without_reliability_the_construct_scale_is_empty() -> None:
    row = power_row(_CONTEXT, _case(tuple([30] * 50), Effect(0.05, -0.05, 0.15), None))

    assert row[17:20] == [None, None, None]
    assert row[21] is None


def test_standardized_effect_scales_by_the_ratio_of_standard_deviations() -> None:
    effect = standardized_effect(2.0, (1.0, 3.0), [0.0, 1.0, 2.0], [0.0, 4.0, 8.0])

    assert effect == Effect(0.5, 0.25, 0.75)
    assert standardized_effect(1.0, (0.0, 2.0), [1.0, 1.0], [1.0, 2.0]) is None
    assert standardized_effect(1.0, (0.0, 2.0), [1.0], [1.0]) is None


def test_units_group_the_prs_by_touched_module_and_window() -> None:
    first = (
        sar_row(1, "o/r", review_activity_score=0.2, fixed_window=1),
        pr_edge_row(1, "o/r", touched_modules=("a", "b")),
    )
    second = (
        sar_row(2, "o/r", review_activity_score=0.6, fixed_window=1),
        pr_edge_row(2, "o/r", touched_modules=("a",)),
    )
    third = (
        sar_row(3, "o/r", review_activity_score=0.9, fixed_window=2, language=Language.TYPESCRIPT),
        pr_edge_row(3, "o/r", touched_modules=("a",)),
    )

    units = units_of([first, second, third])

    assert [(u.module, u.window, u.sars) for u in units] == [
        ("a", 1, (0.2, 0.6)),
        ("a", 2, (0.9,)),
        ("b", 1, (0.2,)),
    ]
    assert units[1].language is Language.TYPESCRIPT


def test_reliability_report_has_a_general_row_and_one_per_language() -> None:
    units = [
        Unit("o__r", f"m{i}", 1, Language.PYTHON, (0.1 * i, 0.1 * i + 0.01, 0.1 * i))
        for i in range(6)
    ] + [Unit("o__s", f"m{i}", 1, Language.TYPESCRIPT, (0.2 * i, 0.2 * i)) for i in range(5)]

    general, rows = reliability_report(_CONTEXT, units)

    assert general.status == "ok"
    assert [row[0] for row in rows] == ["geral", "python", "typescript"]
    assert [row[1] for row in rows] == [11, 6, 5]
    assert all(row[7] in {"ok", "abaixo do corte", "indeterminado"} for row in rows)
    assert [rows[0][-1], rows[1][-1]] == ["principal", "exploratoria"]
