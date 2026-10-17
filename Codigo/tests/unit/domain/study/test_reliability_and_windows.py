from datetime import timedelta

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.study.calendar import STUDY_CALENDAR as CAL
from revarq.domain.study.reliability import (
    Reliability,
    ReliabilityVerdict,
    center_by_repository,
    reliability,
)
from revarq.domain.study.windows import (
    growth_by_window,
    reviewed_by_window,
    snapshot_usable,
    valid_pair_windows,
    valid_pairs_from,
    window_exposures,
)


def test_centering_by_repository_removes_each_repository_mean() -> None:
    centered = center_by_repository([1.0, 3.0, 10.0, 14.0], ["a", "a", "b", "b"])

    assert centered == [-1.0, 1.0, -2.0, 2.0]


def test_the_icc_of_identical_units_with_no_noise_is_one() -> None:
    result = reliability([1.0, 1.0, 5.0, 5.0, 9.0, 9.0], ["u1", "u1", "u2", "u2", "u3", "u3"])

    assert result.icc == pytest.approx(1.0)
    assert result.reliability == pytest.approx(1.0)
    assert result.verdict is ReliabilityVerdict.CONFIRMATORY


def test_the_icc_by_hand_for_two_balanced_units() -> None:
    # unidade A: 1, 3 (média 2); unidade B: 5, 7 (média 6); média geral 4
    # QMB = (2*(2-4)^2 + 2*(6-4)^2) / 1 = 16; QMD = (1+1+1+1) / (4-2) = 2
    # ICC(1) = (16 - 2) / (16 + (2 - 1) * 2) = 14/18
    result = reliability([1.0, 3.0, 5.0, 7.0], ["A", "A", "B", "B"])

    assert result.icc == pytest.approx(14 / 18)
    assert result.median_size == 2.0
    # R = 2 * (7/9) / (1 + 7/9) = 0,875
    assert result.reliability == pytest.approx(0.875)


def test_pure_noise_gives_zero_not_a_negative_icc() -> None:
    result = reliability([1.0, 5.0, 1.0, 5.0], ["A", "A", "B", "B"])

    assert result.icc == 0.0
    assert result.verdict is ReliabilityVerdict.EXPLORATORY


@pytest.mark.parametrize(
    ("value", "verdict"),
    [
        (0.5, ReliabilityVerdict.CONFIRMATORY),
        (0.49, ReliabilityVerdict.CONFIRMATORY_ATTENUATED),
        (0.3, ReliabilityVerdict.CONFIRMATORY_ATTENUATED),
        (0.29, ReliabilityVerdict.EXPLORATORY),
    ],
)
def test_the_verdict_follows_the_thresholds_of_section_7_2(
    value: float, verdict: ReliabilityVerdict
) -> None:
    assert Reliability(0.1, 5.0, value, 3, 15).verdict is verdict


def test_one_unit_or_one_observation_per_unit_cannot_be_estimated() -> None:
    assert reliability([1.0, 2.0], ["A", "A"]).reliability is None
    assert reliability([1.0, 2.0], ["A", "B"]).reliability is None
    assert reliability([1.0, 2.0], ["A", "B"]).verdict is None


def test_mismatched_lengths_are_refused() -> None:
    with pytest.raises(ContractViolation):
        reliability([1.0], ["A", "B"])


def test_exposure_needs_n_min_reviewed_prs_in_the_window() -> None:
    observations = [(1, 0.2, True)] * 9 + [(1, 0.4, False)] + [(2, 0.1, True)] * 10

    rows = window_exposures(observations, 10, CAL)

    assert (rows[0].prs, rows[0].reviewed_prs, rows[0].x) == (10, 9, None)  # 9 < 10 revisados
    assert (rows[1].prs, rows[1].reviewed_prs) == (10, 10)
    assert rows[1].x == pytest.approx(0.1)
    assert len(rows) == 13
    assert rows[2] == rows[2].__class__(3, 0, 0, None)


def test_the_exposure_is_the_mean_of_the_residuals_of_all_prs_of_the_window() -> None:
    observations = [(3, 0.3, True)] * 10 + [(3, -0.1, False)] * 5 + [(3, None, True)]

    row = window_exposures(observations, 10, CAL)[2]

    # os 11 revisados passam o mínimo; média dos 15 resíduos conhecidos
    assert row.x == pytest.approx((10 * 0.3 - 5 * 0.1) / 15)
    assert (row.prs, row.reviewed_prs) == (16, 11)


def test_an_unknown_window_is_refused() -> None:
    with pytest.raises(ContractViolation):
        window_exposures([(14, 0.1, True)], 10, CAL)


def test_snapshot_usable_follows_the_parse_coverage() -> None:
    assert snapshot_usable(100, 90, 0.9)
    assert not snapshot_usable(100, 89, 0.9)
    assert not snapshot_usable(0, 0, 0.9)


def test_growth_pairs_consecutive_snapshots_and_leaves_na_for_gaps_or_zero() -> None:
    edges = {1: 10, 2: 15, 3: None, 4: 20, 5: 0, 6: 3}

    growth = growth_by_window(edges, CAL)

    assert growth[1] == pytest.approx(0.5)
    assert growth[2] is None  # E_3 ausente
    assert growth[3] is None  # E_3 ausente
    assert growth[4] == pytest.approx(-1.0)
    assert growth[5] is None  # E_5 = 0
    assert growth[6] is None  # E_7 ausente
    assert sorted(growth) == list(range(1, 13))


def test_valid_pairs_do_not_need_to_be_consecutive() -> None:
    # x válidos em {1,3,5,7}, g definido em todos: 4 pares (exemplo de T-pares)
    observations = [(k, 0.1, True) for k in (1, 3, 5, 7) for _ in range(10)]
    exposures = window_exposures(observations, 10, CAL)
    growth = dict.fromkeys(range(1, 13), 0.1)

    assert valid_pair_windows(exposures, growth, CAL) == (1, 3, 5, 7)


def test_a_pair_needs_both_the_exposure_and_the_growth() -> None:
    observations = [(k, 0.1, True) for k in (1, 2, 3, 4) for _ in range(10)]
    exposures = window_exposures(observations, 10, CAL)
    growth = {1: 0.1, 2: 0.1, 3: 0.1, 4: None}

    assert valid_pair_windows(exposures, growth, CAL) == (1, 2, 3)


def test_reviewed_by_window_counts_only_reviewed_prs_inside_the_thirteen_windows() -> None:
    start, end = CAL.bounds(1)
    inside = [(start, True), (end - timedelta(seconds=1), True), (start, False)]
    outside = [
        (CAL.start - timedelta(seconds=1), True),
        (CAL.remainder_bounds()[0], True),  # no resto de 41 dias
        (CAL.bounds(13)[1], True),
    ]

    counts = reviewed_by_window(inside + outside, CAL)

    assert counts == (2, *([0] * 12))


def test_valid_pairs_from_the_recorded_inputs_support_the_sensitivities() -> None:
    reviewed = (12, 9, 10, 8, 10, *([0] * 8))
    edges = (1, 2, 4, 5, 5, 6, *([None] * 8))

    primary = valid_pairs_from(reviewed, edges, 10, CAL)
    looser = valid_pairs_from(reviewed, edges, 8, CAL)

    # n_min = 10: janelas 1, 3 e 5; g_1 (E_1, E_2) e g_3 (E_3, E_4) existem, g_5 não (falta E_6)
    assert primary == (1, 3)
    # n_min = 8 acrescenta as janelas 2 (9 revisados) e 4 (8 revisados), ambas com g definido
    assert looser == (1, 2, 3, 4)


def test_valid_pairs_from_refuses_inputs_of_the_wrong_size() -> None:
    with pytest.raises(ContractViolation):
        valid_pairs_from((1, 2), (1, 2, 3), 10, CAL)
