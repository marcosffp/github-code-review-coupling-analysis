import numpy
import pytest
from scipy.stats import rankdata

from revarq.domain.errors import ContractViolation
from revarq.domain.metrics.percentile_rank import PercentileRanker
from revarq.domain.metrics.rank_review_activity_scorer import RankSarScorer
from revarq.domain.metrics.review_activity_scorer import ReviewActivityInputs
from revarq.domain.metrics.winsorized_review_activity_scorer import WinsorizedSarScorer, quantile


def _inputs(dr: float, ti: float, ar: float, nr: int) -> ReviewActivityInputs:
    return ReviewActivityInputs(dr, ti, ar, nr)


def test_ranks_without_ties_run_from_zero_to_one() -> None:
    ranker = PercentileRanker.fit([5.0, 1.0, 3.0])

    assert [ranker.rank(v) for v in (1.0, 3.0, 5.0)] == [0.0, 0.5, 1.0]


def test_ties_take_the_average_rank() -> None:
    # valores 0,0,0,2: os três zeros ocupam os ranks 1,2,3 (média 2); o 2 tem rank 4
    ranker = PercentileRanker.fit([0.0, 0.0, 0.0, 2.0])

    assert ranker.rank(0.0) == pytest.approx((2 - 1) / 3)
    assert ranker.rank(2.0) == 1.0


def test_ranks_match_scipy_rankdata() -> None:
    values = [3.0, 1.0, 4.0, 1.0, 5.0, 9.0, 2.0, 6.0, 5.0, 3.0, 5.0]
    ranker = PercentileRanker.fit(values)
    expected = (rankdata(values, method="average") - 1) / (len(values) - 1)

    assert [ranker.rank(v) for v in values] == pytest.approx(list(expected), abs=1e-12)


def test_constant_and_single_value_samples_rank_one_half() -> None:
    assert PercentileRanker.fit([2.0, 2.0, 2.0]).rank(2.0) == 0.5
    assert PercentileRanker.fit([7.0]).rank(7.0) == 0.5


def test_ranker_rejects_empty_samples_and_unknown_values() -> None:
    with pytest.raises(ContractViolation):
        PercentileRanker.fit([])
    with pytest.raises(ContractViolation):
        PercentileRanker.fit([1.0, 2.0]).rank(1.5)


def test_rank_sar_is_the_mean_of_the_four_rank_columns() -> None:
    rows = [_inputs(0.0, 0.0, 0.0, 0), _inputs(1.0, 2.0, 0.5, 1), _inputs(4.0, 1.0, 1.0, 3)]
    scorer = RankSarScorer.fit(rows)

    # dr: 0,.5,1  ti: 0,1,.5  ar: 0,.5,1  nr: 0,.5,1
    assert scorer.score(rows[0]) == 0.0
    assert scorer.score(rows[1]) == pytest.approx((0.5 + 1.0 + 0.5 + 0.5) / 4)
    assert scorer.score(rows[2]) == pytest.approx((1.0 + 0.5 + 1.0 + 1.0) / 4)


def test_a_pull_request_without_any_review_gets_the_lowest_nr_and_ar_ranks() -> None:
    rows = [_inputs(0.0, 0.0, 0.0, 0), _inputs(0.0, 0.0, 0.0, 0), _inputs(1.0, 1.0, 1.0, 2)]
    scorer = RankSarScorer.fit(rows)

    assert scorer.score(rows[0]) == pytest.approx(0.25)  # empate: rank médio (2-1)/2 = .25...
    assert scorer.score(rows[0]) < scorer.score(rows[2]) == 1.0


def test_rank_sar_rejects_an_empty_fit() -> None:
    with pytest.raises(ContractViolation):
        RankSarScorer.fit([])


def test_quantile_matches_numpy_linear_interpolation() -> None:
    values = sorted([1.0, 2.0, 2.0, 7.0, 11.0, 13.0, 40.0])
    for q in (0.0, 0.01, 0.25, 0.5, 0.99, 1.0):
        assert quantile(values, q) == pytest.approx(float(numpy.quantile(values, q)))


def test_winsorized_sar_clips_the_extreme_before_the_min_max() -> None:
    columns = [float(i) for i in range(100)] + [10_000.0]
    rows = [_inputs(v, v, 1.0, 1) for v in columns]
    scorer = WinsorizedSarScorer.fit(rows)

    low = numpy.quantile(columns, 0.01)
    high = numpy.quantile(columns, 0.99)
    expected_dr = (min(max(10_000.0, low), high) - low) / (high - low)
    # AR e NR são constantes: contribuem 0; DR e TI iguais: soma 0,25 x 2 x componente
    assert scorer.score(rows[-1]) == pytest.approx(0.5 * expected_dr)
    assert scorer.score(rows[-1]) == pytest.approx(0.5)
    assert scorer.score(rows[0]) == 0.0
