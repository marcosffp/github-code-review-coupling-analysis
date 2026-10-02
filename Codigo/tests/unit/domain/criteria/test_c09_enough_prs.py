from collections.abc import Mapping
from types import MappingProxyType

import pytest

from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.c09_enough_prs import EnoughPullRequestsCriterion
from revarq.domain.errors import ContractViolation
from revarq.domain.models.window_index import WindowIndex
from tests.fakes.fake_evidence import FakeEvidence


def _evidence_for(windows: Mapping[int, int]) -> FakeEvidence:
    mapping = {WindowIndex(number): count for number, count in windows.items()}
    return FakeEvidence(eligible_windows=MappingProxyType(mapping))


def _all_windows(*counts: int) -> FakeEvidence:
    return _evidence_for(dict(enumerate(counts, start=1)))


def _criterion(thresholds: AcceptanceThresholds | None = None) -> EnoughPullRequestsCriterion:
    return EnoughPullRequestsCriterion(thresholds or AcceptanceThresholds())


def test_code() -> None:
    assert _criterion().code == "C9"


def test_passes_with_plenty_of_prs_in_every_window() -> None:
    result = _criterion().evaluate(_all_windows(10, 10, 10, 10, 10))

    assert result.passed is True
    assert result.code == "C9"


def test_passes_exactly_at_both_thresholds() -> None:
    result = _criterion().evaluate(_all_windows(2, 2, 2, 2, 12))

    assert result.passed is True
    assert result.detail == "total_eligible_prs=20 >= 20; prs_in_W1=2 >= 2"


def test_fails_when_the_total_is_one_short() -> None:
    result = _criterion().evaluate(_all_windows(2, 2, 2, 2, 11))

    assert result.passed is False
    assert result.detail == "total_eligible_prs=19 < 20"


def test_fails_when_one_window_is_below_the_minimum() -> None:
    result = _criterion().evaluate(_all_windows(30, 30, 1, 30, 30))

    assert result.passed is False
    assert result.detail == "prs_in_W3=1 < 2"


def test_tie_for_the_smallest_window_picks_the_lowest_window_whatever_the_order() -> None:
    reverse_order = {5: 9, 4: 9, 3: 1, 2: 1, 1: 9}

    result = _criterion().evaluate(_evidence_for(reverse_order))

    assert result.detail == "prs_in_W2=1 < 2"


def test_reports_both_failures() -> None:
    result = _criterion().evaluate(_all_windows(1, 1, 1, 1, 1))

    assert result.passed is False
    assert result.detail == "total_eligible_prs=5 < 20; prs_in_W1=1 < 2"


def test_missing_window_counts_as_zero_and_fails_naming_the_window() -> None:
    result = _criterion().evaluate(_evidence_for({1: 10, 2: 10, 3: 10, 5: 10}))

    assert result.passed is False
    assert "prs_in_W4=0 < 2" in result.detail
    assert "missing windows counted as 0: W4" in result.detail


def test_missing_windows_are_all_named_in_order() -> None:
    result = _criterion().evaluate(_evidence_for({3: 50, 5: 50}))

    assert "missing windows counted as 0: W1, W2, W4" in result.detail


def test_empty_mapping_fails_naming_every_window() -> None:
    result = _criterion().evaluate(_evidence_for({}))

    assert result.passed is False
    assert "missing windows counted as 0: W1, W2, W3, W4, W5" in result.detail


def test_missing_window_fails_even_with_zero_thresholds() -> None:
    thresholds = AcceptanceThresholds(min_eligible_prs=0, min_prs_per_window=0)

    result = _criterion(thresholds).evaluate(_evidence_for({1: 5}))

    assert result.passed is False
    assert "missing windows counted as 0: W2, W3, W4, W5" in result.detail


def test_window_count_comes_from_the_thresholds() -> None:
    thresholds = AcceptanceThresholds(min_eligible_prs=3, min_prs_per_window=1, window_count=2)

    assert _criterion(thresholds).evaluate(_evidence_for({1: 1, 2: 2})).passed is True
    assert _criterion(thresholds).evaluate(_evidence_for({1: 0, 2: 3})).passed is False
    assert _criterion(thresholds).evaluate(_evidence_for({1: 3})).passed is False


def test_rejects_window_beyond_window_count() -> None:
    with pytest.raises(ContractViolation):
        _criterion().evaluate(_evidence_for({1: 10, 2: 10, 3: 10, 4: 10, 5: 10, 6: 1}))


def test_rejects_window_beyond_a_smaller_window_count() -> None:
    thresholds = AcceptanceThresholds(window_count=3)

    with pytest.raises(ContractViolation):
        _criterion(thresholds).evaluate(_evidence_for({1: 10, 2: 10, 3: 10, 4: 10}))


def test_rejects_negative_window_count() -> None:
    with pytest.raises(ContractViolation):
        _criterion().evaluate(_all_windows(30, -1, 30, 30, 30))
