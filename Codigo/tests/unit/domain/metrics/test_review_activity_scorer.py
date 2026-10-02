import math

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.metrics.min_max_normalizer import MinMaxNormalizer
from revarq.domain.metrics.review_activity_scorer import (
    SAR_WEIGHTS,
    ReviewActivityInputs,
    ReviewActivityScorer,
)

LOW = ReviewActivityInputs(
    review_density=0.0, iteration_rate=0.0, relative_coverage=0.0, reviewer_count=1
)
HIGH = ReviewActivityInputs(
    review_density=4.0, iteration_rate=2.0, relative_coverage=1.0, reviewer_count=5
)


def test_weights_are_equal_and_sum_to_one() -> None:
    assert SAR_WEIGHTS == (0.25, 0.25, 0.25, 0.25)
    assert math.isclose(sum(SAR_WEIGHTS), 1.0)


def test_all_maximum_components_give_one() -> None:
    scorer = ReviewActivityScorer.fit([LOW, HIGH])

    assert scorer.score(HIGH) == pytest.approx(1.0)


def test_all_minimum_components_give_zero() -> None:
    scorer = ReviewActivityScorer.fit([LOW, HIGH])

    assert scorer.score(LOW) == pytest.approx(0.0)


def test_mixed_row_matches_hand_computation() -> None:
    mixed = ReviewActivityInputs(
        review_density=2.0, iteration_rate=2.0, relative_coverage=0.0, reviewer_count=3
    )
    scorer = ReviewActivityScorer.fit([LOW, HIGH, mixed])

    # norm: DR 0.5, TI 1.0, AR 0.0, reviewers 0.5 -> 0.25 * 2.0
    assert scorer.score(mixed) == pytest.approx(0.5)


def test_fitted_normalizers_are_public_per_component() -> None:
    scorer = ReviewActivityScorer.fit([LOW, HIGH])

    assert scorer.review_density == MinMaxNormalizer(0.0, 4.0)
    assert scorer.iteration_rate == MinMaxNormalizer(0.0, 2.0)
    assert scorer.relative_coverage == MinMaxNormalizer(0.0, 1.0)
    assert scorer.reviewer_count == MinMaxNormalizer(1, 5)


def test_constant_column_contributes_zero() -> None:
    constant = ReviewActivityInputs(
        review_density=4.0, iteration_rate=2.0, relative_coverage=1.0, reviewer_count=3
    )
    scorer = ReviewActivityScorer.fit([constant, constant])

    assert scorer.score(constant) == 0.0


def test_score_stays_within_unit_interval_for_fitted_rows() -> None:
    rows = [LOW, HIGH, ReviewActivityInputs(1.0, 0.5, 0.5, 2)]
    scorer = ReviewActivityScorer.fit(rows)

    assert all(0.0 <= scorer.score(row) <= 1.0 for row in rows)


def test_row_outside_fitted_range_is_rejected() -> None:
    scorer = ReviewActivityScorer.fit([LOW, HIGH])
    outside = ReviewActivityInputs(100.0, 100.0, 1.0, 100)

    with pytest.raises(ContractViolation):
        scorer.score(outside)


def test_fit_of_empty_rows_is_rejected_with_clear_message() -> None:
    with pytest.raises(ContractViolation, match="review activity"):
        ReviewActivityScorer.fit([])


def test_negative_reviewer_count_is_rejected() -> None:
    with pytest.raises(ContractViolation):
        ReviewActivityInputs(
            review_density=0.0, iteration_rate=0.0, relative_coverage=0.0, reviewer_count=-1
        )
