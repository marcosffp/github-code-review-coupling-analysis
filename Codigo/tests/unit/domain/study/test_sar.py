import pytest

from revarq.domain.study.pr_activity import PrActivity
from revarq.domain.study.sar import SarRanks, sar_ranks, weighted_sar
from revarq.domain.study.sar_weights import DEFAULT_SAR_WEIGHTS, EQUAL_SAR_WEIGHTS


def _activity(
    number: int, factors: tuple[float, float, float, int], reviews: int = 1
) -> PrActivity:
    c, i, a, n = factors
    return PrActivity(number, 4, c, i, a, n, reviews)


def test_ranks_are_percentiles_with_the_mean_rank_on_ties() -> None:
    population = [
        _activity(1, (0.0, 0.0, 0.0, 0), 0),
        _activity(2, (0.0, 0.0, 0.5, 1)),
        _activity(3, (1.0, 0.0, 0.5, 1)),
        _activity(4, (2.0, 1.0, 1.0, 3)),
    ]

    ranks = sar_ranks(population)

    # comentários 0,0,1,2: ranks 1,2 empatados -> 1,5 ; (1,5 - 1) / 3
    assert ranks[0].comments == pytest.approx(0.5 / 3)
    assert ranks[1].comments == pytest.approx(0.5 / 3)
    assert ranks[2].comments == pytest.approx(2 / 3)
    assert ranks[3].comments == pytest.approx(1.0)
    # revisores 0,1,1,3: o empate dos dois 1 ocupa os ranks 2 e 3 -> 2,5
    assert ranks[1].reviewers == pytest.approx(1.5 / 3)
    assert ranks[3].reviewers == pytest.approx(1.0)


def test_a_constant_factor_gives_one_half_to_everyone() -> None:
    ranks = sar_ranks([_activity(1, (1.0, 0.0, 0.5, 1)), _activity(2, (2.0, 0.0, 0.7, 2))])

    assert [r.iterations for r in ranks] == [0.5, 0.5]


def test_a_single_pr_population_gives_one_half() -> None:
    assert sar_ranks([_activity(1, (3.0, 1.0, 1.0, 2))])[0].as_tuple() == (0.5, 0.5, 0.5, 0.5)


def test_an_empty_population_gives_no_ranks() -> None:
    assert sar_ranks([]) == []


def test_the_weighted_sar_is_the_weighted_mean_of_the_ranks() -> None:
    ranks = SarRanks(comments=1.0, iterations=0.0, coverage=0.5, reviewers=0.2)

    # 0,30*1 + 0,15*0 + 0,30*0,5 + 0,25*0,2 = 0,50
    assert weighted_sar(ranks, DEFAULT_SAR_WEIGHTS) == pytest.approx(0.50)
    assert weighted_sar(ranks, EQUAL_SAR_WEIGHTS) == pytest.approx((1.0 + 0.0 + 0.5 + 0.2) / 4)


def test_the_sar_stays_in_zero_one_and_reaches_the_extremes() -> None:
    top = SarRanks(1.0, 1.0, 1.0, 1.0)
    bottom = SarRanks(0.0, 0.0, 0.0, 0.0)

    assert weighted_sar(top, DEFAULT_SAR_WEIGHTS) == pytest.approx(1.0)
    assert weighted_sar(bottom, DEFAULT_SAR_WEIGHTS) == 0.0


def test_changing_the_weights_changes_who_stands_out() -> None:
    chatty = SarRanks(comments=1.0, iterations=0.0, coverage=0.0, reviewers=0.0)
    broad = SarRanks(comments=0.0, iterations=0.0, coverage=1.0, reviewers=0.0)

    assert weighted_sar(chatty, EQUAL_SAR_WEIGHTS) == weighted_sar(broad, EQUAL_SAR_WEIGHTS)
    # com os pesos declarados a abrangência e os comentários valem 0,30 cada: empate também
    assert weighted_sar(chatty, DEFAULT_SAR_WEIGHTS) == pytest.approx(0.30)
    iterating = SarRanks(0.0, 1.0, 0.0, 0.0)
    assert weighted_sar(iterating, DEFAULT_SAR_WEIGHTS) < weighted_sar(chatty, DEFAULT_SAR_WEIGHTS)
